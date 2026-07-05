#!/usr/bin/env python3
"""
run.py — the orchestrator entrypoint. Sequences the whole pipeline:

    watch  →  export  →  review (Claude Code)  →  verify  →  annotate  →  upload
                                                      │
                                     gate: findings that fail citation
                                     verification never reach the copy

Modes:
    python run.py --once                 one poll, process everything new, exit
    python run.py --watch                poll loop (interval from config)
    python run.py --file <drive-id>      process one specific Drive file (testing)
    add --dry-run to any mode            do everything except upload

Subprocess contracts this script depends on:

  * Claude Code, headless:
        claude -p "/review <working-copy.md>"        (cwd = repo root)
    Per CLAUDE.md convention the command writes <slug>.review.md next to the
    working copy. If it only prints the review, stdout is salvaged to that
    file when it looks like a review.

  * Citation verifier (the pinned CLI the index rewire must implement):
        python scripts/verify_citations.py <review.md>
               --policy <working-copy.md>
               --index  <standards/controls-index.json>
               --json-out <findings.json>
    Exit 0 on success. findings.json is exactly the shape annotate.py
    consumes: {"findings":[{section,control,anchor,comment}],
               "verification":{raised,verified,dropped}}

Failure semantics (via watch.Ledger):
    per-file isolation — one bad policy never stops the batch; it's marked
    failed, retried on later polls, and parked after MAX_ATTEMPTS with a
    loud line in the report.
"""

from __future__ import annotations

import argparse
import datetime
import json
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from config import CONFIG
from export import ExportError, export_file
from annotate import annotate
from upload import UploadError, upload_results
from watch import Ledger, poll_inbox


def log(msg: str) -> None:
    stamp = datetime.datetime.now().strftime("%H:%M:%S")
    print(f"[{stamp}] {msg}", flush=True)


class StepFailed(RuntimeError):
    """A pipeline step failed for one file; carries which step."""

    def __init__(self, step: str, detail: str):
        super().__init__(f"{step}: {detail}")
        self.step = step


@dataclass
class PipelineResult:
    source_name: str
    review_path: Path
    docx_path: Path
    verification: dict
    uploaded: list


# ---------------------------------------------------------------------------
# Steps
# ---------------------------------------------------------------------------

def step_review(working_copy: Path) -> Path:
    """Invoke Claude Code headless; return the review file path."""
    review_path = working_copy.with_name(working_copy.stem + ".review.md")
    cmd = [CONFIG.claude_bin, "-p", f"{CONFIG.review_command} {working_copy}"]
    log(f"  review   : {' '.join(cmd)}")
    try:
        proc = subprocess.run(
            cmd,
            cwd=CONFIG.repo_root,
            capture_output=True,
            text=True,
            timeout=CONFIG.claude_timeout_s,
        )
    except FileNotFoundError:
        raise StepFailed("review", f"claude binary not found: {CONFIG.claude_bin}")
    except subprocess.TimeoutExpired:
        raise StepFailed("review", f"timed out after {CONFIG.claude_timeout_s}s")
    if proc.returncode != 0:
        raise StepFailed(
            "review", f"claude exited {proc.returncode}: {proc.stderr.strip()[:300]}"
        )

    if not review_path.exists():
        # Salvage: some setups print the review instead of writing the file.
        if "## 1." in proc.stdout or "# Policy Review" in proc.stdout:
            review_path.write_text(proc.stdout, encoding="utf-8")
            log("  review   : file missing; salvaged review from stdout")
        else:
            raise StepFailed(
                "review",
                f"expected {review_path.name} was not written and stdout "
                "doesn't look like a review",
            )
    return review_path


def step_verify(review_path: Path, working_copy: Path) -> tuple[Path, dict]:
    """Run the citation guardrail; return (findings.json path, verification)."""
    findings_path = working_copy.with_name(working_copy.stem + ".findings.json")
    cmd = [
        sys.executable,
        str(CONFIG.verify_script),
        str(review_path),
        "--policy", str(working_copy),
        "--index", str(CONFIG.controls_index),
        "--json-out", str(findings_path),
    ]
    log(f"  verify   : {Path(CONFIG.verify_script).name} …")
    proc = subprocess.run(cmd, cwd=CONFIG.repo_root, capture_output=True, text=True)
    if proc.returncode != 0:
        raise StepFailed(
            "verify", f"exited {proc.returncode}: {proc.stderr.strip()[:300]}"
        )
    if not findings_path.exists():
        raise StepFailed("verify", f"{findings_path.name} was not written")

    doc = json.loads(findings_path.read_text(encoding="utf-8"))
    v = doc.get("verification", {})
    log(
        f"  verify   : {v.get('raised', '?')} raised, "
        f"{v.get('verified', '?')} verified, {v.get('dropped', '?')} dropped"
    )
    return findings_path, doc


def step_annotate(working_copy: Path, findings_doc: dict) -> Path:
    CONFIG.ensure_dirs()
    out = CONFIG.output_dir / (working_copy.stem + ".reviewed.docx")
    r = annotate(working_copy, findings_doc, out)
    log(
        f"  annotate : {r.anchored} anchored, {r.fallback_paragraph} paragraph-level, "
        f"{r.unanchored} unanchored → {out.name}"
    )
    return out


def step_upload(
    service, docx: Path, review_path: Path, sidecar: Path, verification: dict
) -> list:
    # keep the report next to the docx in the reviewed folder
    report_out = CONFIG.output_dir / review_path.name
    report_out.write_text(review_path.read_text(encoding="utf-8"), encoding="utf-8")
    if CONFIG.dry_run:
        log("  upload   : skipped (dry run)")
        return []
    uploaded = upload_results(
        service,
        [docx, report_out],
        sidecar=sidecar,
        verification=verification,
    )
    for u in uploaded:
        log(f"  upload   : {u.action} {u.name}")
    return uploaded


# ---------------------------------------------------------------------------
# One file through the whole pipeline
# ---------------------------------------------------------------------------

def process_file(service, file_meta: dict) -> PipelineResult:
    name = file_meta.get("name", file_meta["id"])
    log(f"processing: {name}")

    try:
        exported = export_file(service, file_meta)
    except ExportError as e:
        raise StepFailed("export", str(e))
    log(f"  export   : {exported.strategy} → {exported.markdown_path.name}")

    review_path = step_review(exported.markdown_path)
    findings_path, findings_doc = step_verify(review_path, exported.markdown_path)
    docx = step_annotate(exported.markdown_path, findings_doc)

    try:
        uploaded = step_upload(
            service, docx, review_path, exported.sidecar_path,
            findings_doc.get("verification", {}),
        )
    except UploadError as e:
        raise StepFailed("upload", str(e))

    return PipelineResult(
        source_name=name,
        review_path=review_path,
        docx_path=docx,
        verification=findings_doc.get("verification", {}),
        uploaded=uploaded,
    )


# ---------------------------------------------------------------------------
# Batch driver
# ---------------------------------------------------------------------------

def run_batch(service, ledger: Ledger) -> tuple[int, int]:
    """One poll → process all candidates. Returns (succeeded, failed)."""
    batch = poll_inbox(service, ledger)

    if batch.unsupported:
        for f in batch.unsupported:
            log(f"skipping  : {f['name']} (unsupported type {f.get('mimeType')})")
    if batch.parked:
        for f in batch.parked:
            log(f"PARKED    : {f['name']} — exhausted retries, needs a human")

    ok = bad = 0
    for f in batch.candidates:
        try:
            process_file(service, f)
            ledger.mark_done(f)
            ok += 1
        except StepFailed as e:
            ledger.mark_failed(f, str(e))
            log(f"  FAILED   : {e} (will retry on a later poll)")
            bad += 1
        except Exception as e:  # unexpected — isolate, don't kill the batch
            ledger.mark_failed(f, f"unexpected: {e!r}")
            log(f"  FAILED   : unexpected {e!r}")
            bad += 1

    if not batch.candidates:
        log("nothing new.")
    return ok, bad


def main() -> int:
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true", help="one poll, then exit")
    mode.add_argument("--watch", action="store_true", help="poll loop")
    mode.add_argument("--file", metavar="DRIVE_ID", help="process one Drive file")
    ap.add_argument("--interval", type=int, default=None,
                    help=f"poll seconds (default {CONFIG.poll_interval_s})")
    ap.add_argument("--dry-run", action="store_true", help="skip the upload step")
    args = ap.parse_args()

    if args.dry_run:
        object.__setattr__(CONFIG, "dry_run", True)

    problems = CONFIG.core_problems()
    if not args.dry_run:
        problems += CONFIG.drive_problems()
    if problems:
        print("configuration problems (see `python config.py`):")
        for p in problems:
            print(f"  ✗ {p}")
        return 2

    from auth import get_service  # deferred: needs google libs + credentials
    service = get_service()
    ledger = Ledger()

    if args.file:
        meta = (
            service.files()
            .get(fileId=args.file, fields="id, name, mimeType, modifiedTime")
            .execute()
        )
        try:
            process_file(service, meta)
            ledger.mark_done(meta)
            return 0
        except StepFailed as e:
            log(f"FAILED: {e}")
            return 1

    if args.once:
        ok, bad = run_batch(service, ledger)
        log(f"done: {ok} succeeded, {bad} failed")
        return 0 if bad == 0 else 1

    interval = args.interval or CONFIG.poll_interval_s
    log(f"watching inbox every {interval}s — Ctrl-C to stop")
    try:
        while True:
            run_batch(service, ledger)
            time.sleep(interval)
    except KeyboardInterrupt:
        log("stopped.")
        return 0


if __name__ == "__main__":
    sys.exit(main())

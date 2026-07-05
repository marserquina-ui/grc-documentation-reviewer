#!/usr/bin/env python3
"""
watch.py — detect new or modified policies in the Google Drive inbox folder.

Strategy: poll `files.list` on the inbox folder (default every 5 minutes).
Push notifications (`changes.watch`) need a public HTTPS webhook, which a
local orchestrator doesn't have; polling is the right fit here.

Because polling is stateless, memory lives in a ledger file
(orchestrator/.watch-ledger.json, gitignored runtime state):

  * Keyed on (file id, modifiedTime) — so EDITING a policy already reviewed
    triggers a re-review. The pipeline reacts to policy changes, not just
    new files.
  * A file is only marked done AFTER the pipeline succeeds (run.py calls
    ledger.mark_done). Failures are retried on the next poll.
  * After MAX_ATTEMPTS failures a file is parked and surfaced in the skip
    report, so one poison file can't wedge the loop.

Usage from run.py:
    from watch import Ledger, poll_inbox
    ledger = Ledger()
    batch = poll_inbox(service, ledger)
    for f in batch.candidates:
        ... run pipeline ...
        ledger.mark_done(f) / ledger.mark_failed(f, reason)

Manual check (after auth.py works):
    python watch.py            # one poll, print what would be processed
"""

from __future__ import annotations

import datetime
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from config import CONFIG, ORCHESTRATOR_DIR

LEDGER_FILE = ORCHESTRATOR_DIR / ".watch-ledger.json"
MAX_ATTEMPTS = 3

# Must stay in sync with export.py's strategy table.
GOOGLE_DOC = "application/vnd.google-apps.document"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
SUPPORTED_MIMES = {GOOGLE_DOC, DOCX, "text/markdown", "text/x-markdown", "text/plain"}

FILE_FIELDS = "id, name, mimeType, modifiedTime"


def _now() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")


def _key(f: dict) -> str:
    """Ledger key: id + modifiedTime, so an edited file reads as new work."""
    return f"{f['id']}@{f.get('modifiedTime', '')}"


# ---------------------------------------------------------------------------
# Ledger — persistent memory of what's been handled
# ---------------------------------------------------------------------------

class Ledger:
    def __init__(self, path: Path = LEDGER_FILE):
        self.path = path
        self._entries: dict[str, dict] = {}
        if path.exists():
            try:
                self._entries = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                # Corrupt ledger: keep it aside rather than crash the loop.
                path.rename(path.with_suffix(".corrupt"))
                self._entries = {}

    def _save(self) -> None:
        self.path.write_text(
            json.dumps(self._entries, indent=2) + "\n", encoding="utf-8"
        )

    def status(self, f: dict) -> str:
        """'new' | 'retry' | 'done' | 'parked' for this (id, modifiedTime)."""
        entry = self._entries.get(_key(f))
        if entry is None:
            return "new"
        if entry["state"] == "done":
            return "done"
        if entry.get("attempts", 0) >= MAX_ATTEMPTS:
            return "parked"
        return "retry"

    def mark_done(self, f: dict) -> None:
        self._entries[_key(f)] = {
            "state": "done",
            "name": f.get("name"),
            "at": _now(),
        }
        self._save()

    def mark_failed(self, f: dict, reason: str) -> None:
        entry = self._entries.setdefault(
            _key(f), {"state": "failed", "name": f.get("name"), "attempts": 0}
        )
        entry["state"] = "failed"
        entry["attempts"] = entry.get("attempts", 0) + 1
        entry["last_error"] = reason
        entry["at"] = _now()
        self._save()

    def parked(self) -> list[dict]:
        """Poison files that exhausted retries — surface these to a human."""
        return [
            {"key": k, **v}
            for k, v in self._entries.items()
            if v.get("state") == "failed" and v.get("attempts", 0) >= MAX_ATTEMPTS
        ]


# ---------------------------------------------------------------------------
# Polling
# ---------------------------------------------------------------------------

@dataclass
class PollResult:
    candidates: list[dict] = field(default_factory=list)   # process these
    retries: list[dict] = field(default_factory=list)      # subset of candidates
    unsupported: list[dict] = field(default_factory=list)  # wrong type, skipped
    parked: list[dict] = field(default_factory=list)       # gave up, needs a human


def list_inbox(service, folder_id: str) -> list[dict]:
    """All non-trashed files in the folder, oldest-modified first, paginated."""
    files: list[dict] = []
    page_token = None
    while True:
        resp = (
            service.files()
            .list(
                q=f"'{folder_id}' in parents and trashed = false",
                fields=f"nextPageToken, files({FILE_FIELDS})",
                orderBy="modifiedTime",
                pageSize=100,
                pageToken=page_token,
            )
            .execute()
        )
        files.extend(resp.get("files", []))
        page_token = resp.get("nextPageToken")
        if not page_token:
            return files


def poll_inbox(service, ledger: Ledger) -> PollResult:
    """One poll: everything in the inbox, sorted into what to do about it."""
    if not CONFIG.inbox_folder_id:
        raise SystemExit("GRC_INBOX_FOLDER_ID is not set (see config.py)")

    result = PollResult()
    for f in list_inbox(service, CONFIG.inbox_folder_id):
        if f.get("mimeType") not in SUPPORTED_MIMES:
            result.unsupported.append(f)
            continue
        status = ledger.status(f)
        if status == "done":
            continue
        if status == "parked":
            result.parked.append(f)
            continue
        if status == "retry":
            result.retries.append(f)
        result.candidates.append(f)
    return result


# ---------------------------------------------------------------------------
# Manual CLI: one poll, report only (does not run the pipeline)
# ---------------------------------------------------------------------------

def main() -> int:
    from auth import get_service  # deferred: CLI-only dependency

    service = get_service()
    ledger = Ledger()
    r = poll_inbox(service, ledger)

    print(f"inbox poll @ {_now()}")
    print(f"  to process : {len(r.candidates)}")
    for f in r.candidates:
        tag = " (retry)" if f in r.retries else ""
        print(f"    - {f['name']}  [{f['mimeType']}]{tag}")
    if r.unsupported:
        print(f"  unsupported (skipped): {len(r.unsupported)}")
        for f in r.unsupported:
            print(f"    - {f['name']}  [{f.get('mimeType')}]")
    if r.parked:
        print(f"  parked after {MAX_ATTEMPTS} failed attempts — needs a human:")
        for f in r.parked:
            print(f"    - {f['name']}")
    if not (r.candidates or r.unsupported or r.parked):
        print("  nothing new.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

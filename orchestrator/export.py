#!/usr/bin/env python3
"""
export.py — pull a policy out of Google Drive as normalized markdown.

This is the automated replacement for the manual File → Download → Markdown
step. Given a Drive file, it writes two things into policies/incoming/:

    <slug>.md            the normalized markdown working copy (read-only
                         subject of the review — the Drive original is
                         never modified)
    <slug>.source.json   provenance sidecar: Drive file id, name, mime type,
                         modified time, export strategy, exported-at stamp.
                         upload.py uses this to route results back; it is
                         also the run's traceability record.

Strategies by source type:

    Google Doc   files.export(mimeType='text/markdown')          [direct]
    .docx        files.copy(as Google Doc) → export → delete copy [convert]
                 Drive itself does the docx→Doc conversion, so no local
                 converter dependency is needed.
    .md / .txt   files.get_media                                  [download]
    anything else → ExportError with a clear message (PDFs and scans are
                 out of scope for a text reviewer; flag them to a human).

Manual test (after auth.py works):
    python export.py <drive-file-id>
"""

from __future__ import annotations

import datetime
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from config import CONFIG

# Drive / MIME constants
GOOGLE_DOC = "application/vnd.google-apps.document"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PLAIN_TEXTS = {"text/markdown", "text/plain", "text/x-markdown"}
EXPORT_MIME = "text/markdown"

# Google's export endpoint caps exported content at 10 MB.
EXPORT_LIMIT_BYTES = 10 * 1024 * 1024


class ExportError(RuntimeError):
    """Raised when a file cannot be turned into a markdown working copy."""


@dataclass(frozen=True)
class ExportResult:
    markdown_path: Path
    sidecar_path: Path
    strategy: str          # 'direct' | 'convert' | 'download'
    source_id: str
    source_name: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def slugify(name: str) -> str:
    """Drive file name → safe filesystem slug ('Access Control Policy v2!' →
    'access-control-policy-v2')."""
    stem = re.sub(r"\.(docx|doc|md|markdown|txt|gdoc)$", "", name, flags=re.I)
    slug = re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-")
    return slug or "policy"


def _unique_path(directory: Path, slug: str, suffix: str) -> Path:
    """Avoid clobbering an in-flight review: policy.md, policy-2.md, ..."""
    candidate = directory / f"{slug}{suffix}"
    n = 2
    while candidate.exists():
        candidate = directory / f"{slug}-{n}{suffix}"
        n += 1
    return candidate


def _normalize(markdown: str) -> str:
    """Light normalization so anchors match reliably later: unify newlines,
    strip trailing whitespace, collapse 3+ blank lines, ensure final newline.
    Deliberately does NOT touch wording — anchor phrases must stay verbatim."""
    text = markdown.replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip("\n") + "\n"


def _decode(data: bytes, context: str) -> str:
    if len(data) > EXPORT_LIMIT_BYTES:
        raise ExportError(f"{context}: content exceeds the 10 MB export limit")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("utf-8", errors="replace")


# ---------------------------------------------------------------------------
# Per-type strategies (each returns raw markdown text)
# ---------------------------------------------------------------------------

def _export_google_doc(service, file_id: str) -> str:
    data = service.files().export(fileId=file_id, mimeType=EXPORT_MIME).execute()
    return _decode(data, "files.export")


def _export_docx_via_temp_copy(service, file_id: str, name: str) -> str:
    """Copy the docx AS a Google Doc (Drive converts), export, delete the copy.
    The temp copy is cleaned up even if the export step fails."""
    temp = (
        service.files()
        .copy(
            fileId=file_id,
            body={
                "name": f"__grc_tmp__{name}",
                "mimeType": GOOGLE_DOC,
            },
        )
        .execute()
    )
    temp_id = temp["id"]
    try:
        return _export_google_doc(service, temp_id)
    finally:
        try:
            service.files().delete(fileId=temp_id).execute()
        except Exception:
            # Never let temp cleanup mask the real result/error; the copy is
            # namespaced __grc_tmp__ so a leaked one is easy to spot.
            pass


def _download_plain(service, file_id: str) -> str:
    data = service.files().get_media(fileId=file_id).execute()
    return _decode(data, "files.get_media")


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def export_file(service, file_meta: dict) -> ExportResult:
    """Export one Drive file (metadata dict with id/name/mimeType/modifiedTime)
    into policies/incoming/ as normalized markdown + provenance sidecar."""
    file_id = file_meta["id"]
    name = file_meta.get("name", file_id)
    mime = file_meta.get("mimeType", "")

    if mime == GOOGLE_DOC:
        strategy, raw = "direct", _export_google_doc(service, file_id)
    elif mime == DOCX:
        strategy, raw = "convert", _export_docx_via_temp_copy(service, file_id, name)
    elif mime in PLAIN_TEXTS:
        strategy, raw = "download", _download_plain(service, file_id)
    elif mime == "application/pdf":
        raise ExportError(
            f"{name!r} is a PDF. PDFs (often scans) are out of scope for the "
            "text reviewer — convert to a Google Doc or docx first."
        )
    else:
        raise ExportError(f"{name!r} has unsupported type {mime!r}")

    markdown = _normalize(raw)
    if not markdown.strip():
        raise ExportError(f"{name!r} exported empty — is the document blank?")

    CONFIG.ensure_dirs()
    slug = slugify(name)
    md_path = _unique_path(CONFIG.incoming_dir, slug, ".md")
    sidecar_path = md_path.with_suffix("").with_suffix(".source.json")

    md_path.write_text(markdown, encoding="utf-8")
    sidecar_path.write_text(
        json.dumps(
            {
                "source_id": file_id,
                "source_name": name,
                "source_mime": mime,
                "source_modified": file_meta.get("modifiedTime"),
                "strategy": strategy,
                "exported_at": datetime.datetime.now(datetime.UTC).isoformat(
                    timespec="seconds"
                ),
                "markdown_file": md_path.name,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    return ExportResult(
        markdown_path=md_path,
        sidecar_path=sidecar_path,
        strategy=strategy,
        source_id=file_id,
        source_name=name,
    )


# ---------------------------------------------------------------------------
# Manual CLI: python export.py <drive-file-id>
# ---------------------------------------------------------------------------

def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python export.py <drive-file-id>")
        return 2
    from auth import get_service  # deferred: CLI-only dependency

    service = get_service()
    meta = (
        service.files()
        .get(fileId=sys.argv[1], fields="id, name, mimeType, modifiedTime")
        .execute()
    )
    try:
        result = export_file(service, meta)
    except ExportError as e:
        print(f"export failed: {e}")
        return 1
    print(f"strategy : {result.strategy}")
    print(f"markdown : {result.markdown_path}")
    print(f"sidecar  : {result.sidecar_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

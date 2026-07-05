#!/usr/bin/env python3
"""
upload.py — return the review artifacts to the Google Drive reviewed folder.

Given the annotated .docx and the review report .md, this uploads both to
GRC_REVIEWED_FOLDER_ID with two behaviors that matter for a GRC tool:

  * Update-not-duplicate. If a file of the same name already exists in the
    reviewed folder, we files.update it instead of creating a twin. Drive
    keeps the previous content as a revision, so re-reviewing a policy
    builds version history on ONE file — a free audit trail — rather than
    littering the folder with duplicates.

  * Provenance rides with the file. The Drive `description` (human-readable)
    and `appProperties` (machine-readable) carry the source document id,
    verification counts, and run stamp, sourced from export.py's
    <slug>.source.json sidecar when present. Anyone opening the reviewed
    copy can see what it came from; tooling can trace it mechanically.

The .docx is uploaded AS a .docx by default — Google Docs opens it with the
comments intact, which is the "marked-up copy" experience. Pass
convert_to_google_doc=True (or --as-gdoc) to convert on upload instead;
comments survive conversion, but the file stops being a portable .docx.

Usage from run.py:
    from upload import upload_results
    uploaded = upload_results(service, [docx_path, report_path],
                              sidecar=sidecar_path,
                              verification={"raised":6,"verified":5,"dropped":1})

Manual CLI (after auth.py works):
    python upload.py out/policy.reviewed.docx out/policy.review.md
"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from dataclasses import dataclass
from pathlib import Path

from config import CONFIG

DOCX_MIME = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)
GOOGLE_DOC = "application/vnd.google-apps.document"

MIME_BY_SUFFIX = {
    ".docx": DOCX_MIME,
    ".md": "text/markdown",
    ".txt": "text/plain",
    ".json": "application/json",
    ".pdf": "application/pdf",
}


class UploadError(RuntimeError):
    pass


@dataclass(frozen=True)
class Uploaded:
    local_path: Path
    file_id: str
    name: str
    action: str            # 'created' | 'updated'
    web_link: str | None


def _now() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")


def _media(path: Path, mimetype: str):
    """Deferred import so tests can monkeypatch and no google dep is needed
    until an actual upload happens."""
    from googleapiclient.http import MediaFileUpload

    return MediaFileUpload(str(path), mimetype=mimetype, resumable=False)


def _load_sidecar(sidecar: Path | None) -> dict:
    if sidecar and Path(sidecar).exists():
        try:
            return json.loads(Path(sidecar).read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {}


def _provenance(sidecar_data: dict, verification: dict | None) -> tuple[str, dict]:
    """Build (description, appProperties) carried on every uploaded file."""
    v = verification or {}
    src_name = sidecar_data.get("source_name", "unknown source")
    src_id = sidecar_data.get("source_id", "")
    stamp = _now()

    description = (
        f"Automated first-pass GRC review of '{src_name}'. "
        f"Verification: {v.get('raised', '?')} raised, "
        f"{v.get('verified', '?')} verified, {v.get('dropped', '?')} dropped. "
        f"Run: {stamp}. Findings cite NIST 800-53 Rev 5 controls; a human "
        "must confirm each finding before applying any edit."
    )
    app_properties = {
        "grc_source_id": src_id,
        "grc_run_at": stamp,
        "grc_verified": str(v.get("verified", "")),
        "grc_dropped": str(v.get("dropped", "")),
    }
    return description, app_properties


def _find_existing(service, folder_id: str, name: str) -> str | None:
    """Existing non-trashed file with this exact name in the folder, or None."""
    safe = name.replace("'", "\\'")
    resp = (
        service.files()
        .list(
            q=(
                f"name = '{safe}' and '{folder_id}' in parents "
                "and trashed = false"
            ),
            fields="files(id, name)",
            pageSize=1,
        )
        .execute()
    )
    files = resp.get("files", [])
    return files[0]["id"] if files else None


def upload_one(
    service,
    path: Path,
    *,
    folder_id: str,
    description: str,
    app_properties: dict,
    convert_to_google_doc: bool = False,
) -> Uploaded:
    path = Path(path)
    if not path.exists():
        raise UploadError(f"file not found: {path}")

    src_mime = MIME_BY_SUFFIX.get(path.suffix.lower(), "application/octet-stream")
    media = _media(path, src_mime)

    body: dict = {
        "name": path.name,
        "description": description,
        "appProperties": app_properties,
    }
    if convert_to_google_doc and path.suffix.lower() == ".docx":
        body["mimeType"] = GOOGLE_DOC  # Drive converts on create

    existing_id = _find_existing(service, folder_id, path.name)
    if existing_id:
        # update = new revision on the same file: version history, no twins.
        f = (
            service.files()
            .update(
                fileId=existing_id,
                body={k: v for k, v in body.items() if k != "name"},
                media_body=media,
                fields="id, name, webViewLink",
            )
            .execute()
        )
        action = "updated"
    else:
        body["parents"] = [folder_id]
        f = (
            service.files()
            .create(
                body=body,
                media_body=media,
                fields="id, name, webViewLink",
            )
            .execute()
        )
        action = "created"

    return Uploaded(
        local_path=path,
        file_id=f["id"],
        name=f.get("name", path.name),
        action=action,
        web_link=f.get("webViewLink"),
    )


def upload_results(
    service,
    paths: list[Path],
    *,
    sidecar: Path | None = None,
    verification: dict | None = None,
    convert_to_google_doc: bool = False,
    folder_id: str | None = None,
) -> list[Uploaded]:
    """Upload all review artifacts for one run, sharing one provenance stamp."""
    folder = folder_id or CONFIG.reviewed_folder_id
    if not folder:
        raise UploadError("GRC_REVIEWED_FOLDER_ID is not set (see config.py)")

    description, app_properties = _provenance(_load_sidecar(sidecar), verification)
    results = []
    for p in paths:
        results.append(
            upload_one(
                service,
                Path(p),
                folder_id=folder,
                description=description,
                app_properties=app_properties,
                convert_to_google_doc=convert_to_google_doc,
            )
        )
    return results


# ---------------------------------------------------------------------------
# Manual CLI
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--sidecar", type=Path, default=None,
                    help="export.py .source.json for provenance")
    ap.add_argument("--as-gdoc", action="store_true",
                    help="convert the .docx to a native Google Doc on upload")
    args = ap.parse_args()

    from auth import get_service  # deferred: CLI-only dependency

    service = get_service()
    try:
        results = upload_results(
            service,
            args.files,
            sidecar=args.sidecar,
            convert_to_google_doc=args.as_gdoc,
        )
    except UploadError as e:
        print(f"upload failed: {e}")
        return 1

    for r in results:
        print(f"{r.action:8} {r.name}  ({r.file_id})")
        if r.web_link:
            print(f"         {r.web_link}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

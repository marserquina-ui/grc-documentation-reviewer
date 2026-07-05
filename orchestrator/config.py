#!/usr/bin/env python3
"""
config.py — central configuration for the GRC Policy Reviewer orchestrator.

Every other orchestrator script imports from here; nothing else reads
os.environ directly. Resolution order for each setting:

    1. Environment variable (e.g. GRC_INBOX_FOLDER_ID)
    2. orchestrator/.env file, KEY=VALUE lines (optional, gitignored)
    3. Built-in default (paths and flags only — Drive IDs have no default)

Self-check:
    python config.py            # print resolved config, flag problems
    python config.py --strict   # exit non-zero if anything required is missing

Add `.env` to orchestrator/.gitignore — it may hold folder IDs you don't
want published, and keeping all secrets out of Git is the point.
"""

from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass, field, fields
from pathlib import Path

# ---------------------------------------------------------------------------
# Locations (anchored on this file, so scripts work from any CWD)
# ---------------------------------------------------------------------------

ORCHESTRATOR_DIR = Path(__file__).resolve().parent
REPO_ROOT = ORCHESTRATOR_DIR.parent          # orchestrator/ sits in the repo root
ENV_FILE = ORCHESTRATOR_DIR / ".env"

_TRUE = {"1", "true", "yes", "on"}


def _load_env_file(path: Path) -> dict[str, str]:
    """Parse simple KEY=VALUE lines; ignore blanks, comments, and malformed lines."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        values[key.strip()] = val.strip().strip('"').strip("'")
    return values


_ENV_FILE_VALUES = _load_env_file(ENV_FILE)


def _get(key: str, default: str | None = None) -> str | None:
    """Env var wins, then .env file, then default."""
    return os.environ.get(key) or _ENV_FILE_VALUES.get(key) or default


def _get_bool(key: str, default: bool) -> bool:
    raw = _get(key)
    return default if raw is None else raw.lower() in _TRUE


def _get_int(key: str, default: int) -> int:
    raw = _get(key)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        raise SystemExit(f"config error: {key}={raw!r} is not an integer")


# ---------------------------------------------------------------------------
# The configuration object
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Config:
    # --- Google Drive (required for automation; no safe default exists) ---
    inbox_folder_id: str | None = field(
        default_factory=lambda: _get("GRC_INBOX_FOLDER_ID")
    )
    reviewed_folder_id: str | None = field(
        default_factory=lambda: _get("GRC_REVIEWED_FOLDER_ID")
    )

    # --- OAuth artifacts (created by auth.py; both gitignored) ---
    credentials_file: Path = ORCHESTRATOR_DIR / "credentials.json"
    token_file: Path = ORCHESTRATOR_DIR / "token.json"

    # --- Repo paths (the contract between orchestrator and agent core) ---
    repo_root: Path = REPO_ROOT
    incoming_dir: Path = REPO_ROOT / "policies" / "incoming"
    output_dir: Path = REPO_ROOT / "policies" / "reviewed"
    controls_index: Path = REPO_ROOT / "standards" / "controls-index.json"
    manifest_file: Path = REPO_ROOT / "manifest.yaml"
    verify_script: Path = REPO_ROOT / "scripts" / "verify_citations.py"

    # --- Claude Code headless invocation ---
    claude_bin: str = field(default_factory=lambda: _get("GRC_CLAUDE_BIN", "claude"))
    review_command: str = "/review"          # slash command defined in .claude/commands/
    claude_timeout_s: int = field(
        default_factory=lambda: _get_int("GRC_CLAUDE_TIMEOUT_S", 600)
    )

    # --- Run behavior ---
    poll_interval_s: int = field(
        default_factory=lambda: _get_int("GRC_POLL_INTERVAL_S", 300)
    )
    redline: bool = field(default_factory=lambda: _get_bool("GRC_REDLINE", False))
    dry_run: bool = field(default_factory=lambda: _get_bool("GRC_DRY_RUN", False))

    # -----------------------------------------------------------------
    # Validation — two tiers, because the manual review path (Steps 1–4)
    # must work before any Drive setup exists.
    # -----------------------------------------------------------------

    def core_problems(self) -> list[str]:
        """Problems that break even a manual, no-Drive review."""
        problems: list[str] = []
        if not self.repo_root.exists():
            problems.append(f"repo root not found: {self.repo_root}")
        if not self.manifest_file.exists():
            problems.append(f"manifest.yaml not found: {self.manifest_file}")
        if not self.controls_index.exists():
            problems.append(
                f"controls-index.json not found: {self.controls_index} "
                "(run scripts/sync_controls.py first)"
            )
        if not self.verify_script.exists():
            problems.append(f"verify_citations.py not found: {self.verify_script}")
        if shutil.which(self.claude_bin) is None:
            problems.append(
                f"claude binary not on PATH: {self.claude_bin!r} "
                "(set GRC_CLAUDE_BIN if it lives elsewhere)"
            )
        return problems

    def drive_problems(self) -> list[str]:
        """Additional problems that break the automated Drive pipeline."""
        problems: list[str] = []
        if not self.inbox_folder_id:
            problems.append("GRC_INBOX_FOLDER_ID is not set")
        if not self.reviewed_folder_id:
            problems.append("GRC_REVIEWED_FOLDER_ID is not set")
        if self.inbox_folder_id and self.inbox_folder_id == self.reviewed_folder_id:
            problems.append(
                "inbox and reviewed folder IDs are identical — the pipeline "
                "would re-ingest its own output in a loop"
            )
        if not self.credentials_file.exists():
            problems.append(
                f"credentials.json not found: {self.credentials_file} "
                "(download the OAuth client from Google Cloud Console)"
            )
        # token.json intentionally not required: auth.py creates it on first run.
        return problems

    def ensure_dirs(self) -> None:
        """Create the working directories the pipeline writes into."""
        self.incoming_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)


# Module-level singleton: `from config import CONFIG`
CONFIG = Config()


# ---------------------------------------------------------------------------
# Self-check CLI
# ---------------------------------------------------------------------------

def _mask(value: str | None) -> str:
    if not value:
        return "(not set)"
    return value if len(value) <= 8 else f"{value[:4]}…{value[-4:]}"


def main() -> int:
    strict = "--strict" in sys.argv
    c = CONFIG

    print("GRC Policy Reviewer — orchestrator configuration")
    print(f"  env file            : {ENV_FILE} {'(loaded)' if _ENV_FILE_VALUES else '(absent)'}")
    print()
    print("  [repo]")
    print(f"  repo root           : {c.repo_root}")
    print(f"  manifest            : {c.manifest_file}")
    print(f"  controls index      : {c.controls_index}")
    print(f"  verify script       : {c.verify_script}")
    print(f"  incoming dir        : {c.incoming_dir}")
    print(f"  output dir          : {c.output_dir}")
    print()
    print("  [google drive]")
    print(f"  inbox folder id     : {_mask(c.inbox_folder_id)}")
    print(f"  reviewed folder id  : {_mask(c.reviewed_folder_id)}")
    print(f"  credentials         : {c.credentials_file} {'(present)' if c.credentials_file.exists() else '(missing)'}")
    print(f"  token               : {c.token_file} {'(present)' if c.token_file.exists() else '(will be created by auth.py)'}")
    print()
    print("  [claude code]")
    print(f"  binary              : {c.claude_bin}")
    print(f"  review command      : {c.review_command}")
    print(f"  timeout             : {c.claude_timeout_s}s")
    print()
    print("  [run behavior]")
    print(f"  poll interval       : {c.poll_interval_s}s")
    print(f"  redline mode        : {c.redline}")
    print(f"  dry run             : {c.dry_run}")
    print()

    core = c.core_problems()
    drive = c.drive_problems()

    if core:
        print("  CORE problems (manual review will fail):")
        for p in core:
            print(f"    ✗ {p}")
    else:
        print("  ✓ core review path looks ready")

    if drive:
        print("  DRIVE problems (automation not ready — manual review unaffected):")
        for p in drive:
            print(f"    ✗ {p}")
    else:
        print("  ✓ drive automation path looks ready")

    if strict and (core or drive):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

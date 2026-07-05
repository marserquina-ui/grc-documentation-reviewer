#!/usr/bin/env python3
"""
verify_citations.py — the no-invention guardrail, index edition.

Takes a review, the policy it reviewed, and the version-pinned control
index, and mechanically verifies every finding:

    1. cited at all?            uncited bullets are dropped
    2. control id real?         must be in controls-index.json valid_ids
    3. control in scope?        optional --baseline / --families enforcement
    4. anchor in the policy?    verbatim first, then a whitespace/quote-
                                normalized fallback (export line-wrapping
                                must not cause false drops)

Missing Clauses exemption: a clause the policy omits has no text to point
at, so `Anchor: none` passes on control-id verification alone, and a
Missing-Clauses anchor that doesn't match the policy is normalized to
none (annotate.py rolls those up to the title) rather than dropped.

Every drop is reported with its reason — a silent gate is an
untrustworthy gate.

Exit codes: drops are the guardrail WORKING, so the exit is 0 even when
findings are dropped. Non-zero means an operational failure (missing
file, unreadable index). --fail-on-drop flips that for fixture tests/CI.

CLI (the contract run.py invokes):
    python scripts/verify_citations.py <review.md>
           --policy <working-copy.md>
           --index  <standards/controls-index.json>
           --json-out <findings.json>
           [--baseline low|moderate|high] [--families AC,IA]
           [--fail-on-drop]

Output findings.json (the shape annotate.py consumes):
    {
      "findings":     [{section, control, anchor, comment}, ...]   # verified only
      "verification": {"raised": N, "verified": M, "dropped": K},
      "dropped":      [{section, control, reason, excerpt}, ...],  # transparency
      "scope":        {"baseline": ..., "families": [...],
                       "catalog_version": ...}
    }
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from parse_findings import Finding, parse_review  # noqa: E402

MISSING_CLAUSES = "missing clauses"


# ---------------------------------------------------------------------------
# Anchor matching
# ---------------------------------------------------------------------------

_CURLY = {"\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'"}


def _normalize(s: str) -> str:
    for k, v in _CURLY.items():
        s = s.replace(k, v)
    return re.sub(r"\s+", " ", s).strip()


def anchor_in_policy(anchor: str, policy: str, policy_norm: str) -> str | None:
    """Return match mode ('exact' | 'normalized') or None."""
    if anchor in policy:
        return "exact"
    if _normalize(anchor) in policy_norm:
        return "normalized"
    return None


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

@dataclass
class Verdict:
    finding: Finding
    ok: bool
    reason: str | None = None       # set when dropped
    match_mode: str | None = None   # exact | normalized | none-exempt
    anchor_out: str | None = None   # anchor to emit (may be normalized to None)


def verify_finding(
    f: Finding,
    valid_ids: set[str],
    scoped_ids: set[str] | None,
    policy: str,
    policy_norm: str,
) -> Verdict:
    if not f.cited:
        return Verdict(f, False, reason="no citation line")

    if not f.control:
        return Verdict(f, False, reason="citation has no control id")

    if f.control not in valid_ids:
        return Verdict(
            f, False, reason=f"control {f.control} not in the catalog"
        )

    if scoped_ids is not None and f.control not in scoped_ids:
        return Verdict(
            f, False,
            reason=f"control {f.control} is outside the review scope",
        )

    is_missing_clause = f.section.strip().lower() == MISSING_CLAUSES

    if f.anchor_none or (is_missing_clause and not f.anchor):
        return Verdict(f, True, match_mode="none-exempt", anchor_out=None)

    if not f.anchor:
        return Verdict(f, False, reason="citation has no anchor")

    mode = anchor_in_policy(f.anchor, policy, policy_norm)
    if mode:
        return Verdict(f, True, match_mode=mode, anchor_out=f.anchor)

    if is_missing_clause:
        # Can't fail to point at text that doesn't exist: normalize to none.
        return Verdict(f, True, match_mode="none-exempt", anchor_out=None)

    return Verdict(
        f, False,
        reason=f'anchor not found in policy: "{f.anchor[:60]}"',
    )


def build_scope(index: dict, baseline: str | None,
                families: list[str] | None) -> set[str] | None:
    """Optional scope set; None means id-validity only."""
    if not baseline and not families:
        return None
    ids = set(
        index["baseline_index"][baseline] if baseline else index["valid_ids"]
    )
    if families:
        fams = {f.strip().upper() for f in families}
        ids = {cid for cid in ids if cid.split("-")[0] in fams}
    return ids


def run(review_path: Path, policy_path: Path, index_path: Path,
        json_out: Path, baseline: str | None,
        families: list[str] | None) -> dict:
    index = json.loads(index_path.read_text(encoding="utf-8"))
    valid_ids = set(index["valid_ids"])
    scoped_ids = build_scope(index, baseline, families)

    policy = policy_path.read_text(encoding="utf-8")
    policy_norm = _normalize(policy)

    parsed = parse_review(review_path.read_text(encoding="utf-8"))

    verified, dropped = [], []
    for f in parsed.findings:
        v = verify_finding(f, valid_ids, scoped_ids, policy, policy_norm)
        if v.ok:
            verified.append(
                {
                    "section": f.section,
                    "control": f.control,
                    "anchor": v.anchor_out,
                    "comment": f.comment,
                    "match": v.match_mode,
                }
            )
        else:
            dropped.append(
                {
                    "section": f.section,
                    "control": f.control,
                    "reason": v.reason,
                    "excerpt": f.comment[:100],
                }
            )

    doc = {
        "findings": verified,
        "verification": {
            "raised": parsed.raised,
            "verified": len(verified),
            "dropped": len(dropped),
        },
        "dropped": dropped,
        "scope": {
            "baseline": baseline,
            "families": families,
            "catalog_version": index.get("source", {}).get("catalog_version"),
        },
    }
    json_out.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return doc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("review", type=Path)
    ap.add_argument("--policy", type=Path, required=True)
    ap.add_argument("--index", type=Path, required=True)
    ap.add_argument("--json-out", type=Path, required=True)
    ap.add_argument("--baseline", choices=["low", "moderate", "high"],
                    default=None)
    ap.add_argument("--families", default=None,
                    help="comma-separated, e.g. AC,IA")
    ap.add_argument("--fail-on-drop", action="store_true")
    args = ap.parse_args()

    for p, label in [(args.review, "review"), (args.policy, "policy"),
                     (args.index, "index")]:
        if not p.exists():
            print(f"error: {label} file not found: {p}", file=sys.stderr)
            return 2

    families = args.families.split(",") if args.families else None
    doc = run(args.review, args.policy, args.index, args.json_out,
              args.baseline, families)

    v = doc["verification"]
    print(f"{v['raised']} raised, {v['verified']} verified, "
          f"{v['dropped']} dropped "
          f"(catalog {doc['scope']['catalog_version']})")
    for d in doc["dropped"]:
        print(f"  DROPPED [{d['section']}] {d['control'] or 'no-control'}: "
              f"{d['reason']}")

    if args.fail_on_drop and v["dropped"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

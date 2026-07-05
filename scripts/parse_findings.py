#!/usr/bin/env python3
"""
parse_findings.py — turn <slug>.review.md into structured findings.

This file DEFINES the citation-format contract. CLAUDE.md instructs the
reviewer to emit it; this parser reads it; verify_citations.py judges it;
annotate.py renders it. One format, four consumers.

=========================  THE CITATION FORMAT  =========================
(This spec belongs verbatim in CLAUDE.md.)

A finding is a top-level markdown bullet under one of the four findings
sections of the eight-section schema:

    ## 3. Missing Clauses
    ## 4. Control Gaps
    ## 5. Weak Wordings
    ## 6. Outdated References

Each finding's LAST line is its citation:

    Control: <ID> · Anchor: "<exact text copied from the policy>"

  * <ID> is one NIST 800-53 Rev 5 control id, enhancement notation allowed:
    AC-2, AC-2(3), IA-2(1). Exactly one control per finding — split
    multi-control observations into separate findings.
  * The anchor is copied VERBATIM from the policy under review (it will be
    checked byte-for-byte). Straight or curly quotes both accepted.
  * Missing Clauses only: the policy contains no text to point at, so
    write `Anchor: none`. Control-id verification still applies.
  * Everything in the bullet above the citation line is the finding's
    comment — the explanation a human will read in the docx margin.

Example:

    ## 5. Weak Wordings
    - "should" is not enforceable and "promptly" has no defined
      interval. Replace with a defined disablement period.
      Control: AC-2 · Anchor: "removed promptly upon termination"

==========================================================================

Accounting rule (deliberate): ANY top-level bullet in a findings section
counts as a raised finding, even if its citation line is missing or
malformed. Uncited findings parse with control=None/anchor=None and will
be dropped by the verifier — visibly, in the raised/dropped counts. If we
ignored them instead, a reviewer that omitted citations would slip past
the gate uncounted.

Sections 1-2 and 7-8 (scope, summary, recommended edits, open questions)
are not gated and produce no findings.

Usage:
    from parse_findings import parse_review
    parsed = parse_review(Path("x.review.md").read_text())
    parsed.findings   # list[Finding]

CLI (debugging):
    python parse_findings.py x.review.md [--json]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Findings sections (matched on name, tolerant of numbering).
FINDINGS_SECTIONS = {
    "missing clauses",
    "control gaps",
    "weak wordings",
    "outdated references",
}

# ## 5. Weak Wordings   /   ## Weak Wordings
SECTION_RE = re.compile(r"^##\s+(?:\d+\.\s*)?(.+?)\s*$")

# Top-level bullet (findings) vs indented continuation.
BULLET_RE = re.compile(r"^[-*]\s+(.*)$")
CONTINUATION_RE = re.compile(r"^\s+(\S.*)$")

# 800-53 id with optional enhancement: AC-2, AC-2(3), IA-2(1)
CONTROL_ID = r"[A-Z]{2}-\d+(?:\(\d+\))?"

# The citation line. Tolerant of: '·' or '-' separator, straight/curly
# quotes, case of the keywords, extra spacing, `Anchor: none`.
_QUOTE_OPEN = "[\"\u201c]"
_QUOTE_CLOSE = "[\"\u201d]"
CITATION_RE = re.compile(
    rf"Control:\s*(?P<control>{CONTROL_ID})?\s*"
    rf"(?:[·\-–—]\s*)?"
    rf"Anchor:\s*(?:(?P<none>none)|{_QUOTE_OPEN}(?P<anchor>.+?){_QUOTE_CLOSE})\s*$",
    re.IGNORECASE,
)
# Citation line with only a Control (older/degenerate form): still capture id.
CONTROL_ONLY_RE = re.compile(
    rf"Control:\s*(?P<control>{CONTROL_ID})\s*$", re.IGNORECASE
)


@dataclass
class Finding:
    section: str                 # canonical section name
    control: str | None          # 'AC-2(3)' or None if missing/malformed
    anchor: str | None           # verbatim policy text, or None
    anchor_none: bool            # True when 'Anchor: none' was explicit
    comment: str                 # human explanation (bullet minus citation)
    cited: bool                  # a citation line was found at all
    raw: str                     # full original bullet text

    def to_dict(self) -> dict:
        return {
            "section": self.section,
            "control": self.control,
            "anchor": self.anchor,
            "anchor_none": self.anchor_none,
            "comment": self.comment,
            "cited": self.cited,
        }


@dataclass
class ParsedReview:
    title: str | None
    findings: list[Finding] = field(default_factory=list)
    sections_seen: list[str] = field(default_factory=list)

    @property
    def raised(self) -> int:
        return len(self.findings)


def _canonical(section: str) -> str:
    return re.sub(r"\s+", " ", section).strip().lower()


def _split_citation(bullet_lines: list[str]) -> tuple[str, dict]:
    """Given the lines of one bullet, peel the trailing citation line.
    Returns (comment_text, citation_info)."""
    info = {"control": None, "anchor": None, "anchor_none": False, "cited": False}
    body = list(bullet_lines)

    # The citation is the LAST non-empty line of the bullet by contract,
    # but be forgiving: scan from the end for the first line that matches.
    for i in range(len(body) - 1, -1, -1):
        line = body[i].strip()
        if not line:
            continue
        if m := CITATION_RE.search(line):
            info["cited"] = True
            info["control"] = (m.group("control") or None)
            if m.group("none"):
                info["anchor_none"] = True
            else:
                info["anchor"] = m.group("anchor")
            # everything before this line (plus any prefix on the same line
            # before 'Control:') is comment
            prefix = line[: m.start()].strip().rstrip("·-–— ")
            del body[i:]
            if prefix:
                body.append(prefix)
            break
        if m := CONTROL_ONLY_RE.search(line):
            info["cited"] = True
            info["control"] = m.group("control")
            del body[i:]
            break
        break  # last non-empty line isn't a citation -> uncited finding

    comment = " ".join(part.strip() for part in body if part.strip())
    return comment, info


def parse_review(text: str) -> ParsedReview:
    lines = text.splitlines()
    title = None
    for ln in lines:
        if ln.startswith("# "):
            title = ln[2:].strip()
            break

    parsed = ParsedReview(title=title)
    current_section: str | None = None
    in_findings_section = False
    bullet_buf: list[str] = []
    section_display = ""

    def flush_bullet():
        nonlocal bullet_buf
        if not bullet_buf or not in_findings_section:
            bullet_buf = []
            return
        comment, info = _split_citation(bullet_buf)
        parsed.findings.append(
            Finding(
                section=section_display,
                control=info["control"],
                anchor=info["anchor"],
                anchor_none=info["anchor_none"],
                comment=comment,
                cited=info["cited"],
                raw="\n".join(bullet_buf),
            )
        )
        bullet_buf = []

    for raw in lines:
        line = raw.rstrip()

        if m := SECTION_RE.match(line):
            flush_bullet()
            name = m.group(1)
            current_section = _canonical(name)
            in_findings_section = current_section in FINDINGS_SECTIONS
            section_display = name.strip()
            parsed.sections_seen.append(section_display)
            continue

        if m := BULLET_RE.match(line):
            flush_bullet()
            if in_findings_section:
                bullet_buf = [m.group(1)]
            continue

        if bullet_buf and CONTINUATION_RE.match(raw):
            bullet_buf.append(raw.strip())
            continue

        if not line.strip():
            # blank line ends a bullet only if the next content isn't
            # indented — simplest safe rule: flush on blank.
            flush_bullet()

    flush_bullet()
    return parsed


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("review", type=Path)
    ap.add_argument("--json", action="store_true", help="emit findings as JSON")
    args = ap.parse_args()

    parsed = parse_review(args.review.read_text(encoding="utf-8"))

    if args.json:
        print(json.dumps([f.to_dict() for f in parsed.findings], indent=2))
        return 0

    print(f"title    : {parsed.title}")
    print(f"sections : {', '.join(parsed.sections_seen)}")
    print(f"raised   : {parsed.raised}")
    for f in parsed.findings:
        cite = f.control or "NO-CONTROL"
        if f.anchor_none:
            cite += " · anchor: none"
        elif f.anchor:
            cite += f' · anchor: "{f.anchor[:40]}…"' if len(f.anchor) > 40 else f' · anchor: "{f.anchor}"'
        else:
            cite += " · NO-ANCHOR"
        flag = "" if f.cited else "   [UNCITED — will be dropped]"
        print(f"  [{f.section}] {cite}{flag}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

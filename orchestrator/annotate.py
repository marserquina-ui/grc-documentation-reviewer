#!/usr/bin/env python3
"""
annotate.py — build the annotated .docx: the policy's working copy with each
verified finding attached as a Word comment anchored to its exact clause.

Design: we GENERATE the docx from the markdown working copy rather than
editing an existing file. Because we control run boundaries, each anchor
phrase becomes its own run wrapped in commentRangeStart/End markers —
deterministic anchoring, no run-fragment hunting, no third-party docx
library. Output is plain OOXML zipped with the stdlib.

Comments in OOXML need six cross-linked parts, all written here:
    word/comments.xml            the comment text
    word/commentsExtended.xml    threading metadata (w15)
    word/commentsIds.xml         durable ids (w16cid)
    word/commentsExtensible.xml  (w16cex)
    word/_rels/document.xml.rels relationships
    [Content_Types].xml          part declarations

Inputs:
    working copy   policies/incoming/<slug>.md   (from export.py — verbatim
                   text matters: anchors must match exactly)
    findings JSON  the verified findings, shape:
        {
          "findings": [
            {"section": "Weak Wordings",
             "control": "AC-2",
             "anchor": "removed promptly upon termination",
             "comment": "\"should\" is not enforceable..."}
          ],
          "verification": {"raised": 10, "verified": 10, "dropped": 0}
        }
    (parse_findings.py will emit this shape from <policy>.review.md;
     until then the JSON can be authored directly.)

Anchoring rules:
    1. exact substring match in a paragraph → comment wraps that text
    2. anchor not found anywhere → comment attaches to the document title
       with an [unanchored] prefix, and is counted in the result
    3. overlapping anchors in one paragraph → later one falls back to
       wrapping the whole paragraph

A summary comment (verification counts, run stamp) is always anchored on
the title line, so the review's integrity is visible at the top.

Usage:
    python annotate.py policies/incoming/policy.md findings.json -o out.docx
Library:
    from annotate import annotate; result = annotate(md_path, findings, out)

Redline mode (tracked changes) is deliberately NOT implemented here yet —
comments-only is the default overlay; --redline is a future, explicit opt-in.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

AUTHOR = "GRC Policy Reviewer"
INITIALS = "GRC"

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
W15 = 'xmlns:w15="http://schemas.microsoft.com/office/word/2012/wordml"'
W16CID = 'xmlns:w16cid="http://schemas.microsoft.com/office/word/2016/wordml/cid"'
W16CEX = 'xmlns:w16cex="http://schemas.microsoft.com/office/word/2018/wordml/cex"'


# ---------------------------------------------------------------------------
# Markdown working copy -> logical blocks (text kept verbatim)
# ---------------------------------------------------------------------------

@dataclass
class Block:
    kind: str          # 'h1' | 'h2' | 'h3' | 'bullet' | 'number' | 'para'
    text: str


def parse_markdown(md: str) -> list[Block]:
    blocks: list[Block] = []
    para_buf: list[str] = []

    def flush():
        if para_buf:
            blocks.append(Block("para", " ".join(para_buf)))
            para_buf.clear()

    for raw in md.splitlines():
        line = raw.rstrip()
        if not line.strip():
            flush()
            continue
        if m := re.match(r"^(#{1,3})\s+(.*)$", line):
            flush()
            blocks.append(Block(f"h{len(m.group(1))}", m.group(2)))
        elif m := re.match(r"^\s*[-*]\s+(.*)$", line):
            flush()
            blocks.append(Block("bullet", m.group(1)))
        elif m := re.match(r"^\s*\d+[.)]\s+(.*)$", line):
            flush()
            blocks.append(Block("number", m.group(1)))
        else:
            para_buf.append(line.strip())
    flush()
    return blocks


# ---------------------------------------------------------------------------
# Comment plumbing
# ---------------------------------------------------------------------------

@dataclass
class Comment:
    cid: int
    text: str


@dataclass
class AnnotateResult:
    docx_path: Path
    total: int
    anchored: int
    fallback_paragraph: int
    unanchored: int
    unanchored_controls: list[str] = field(default_factory=list)


def _comment_body(f: dict) -> str:
    control = f.get("control") or "—"
    section = f.get("section") or "Finding"
    return f"[{section}] {control} — {f.get('comment', '').strip()}"


# ---------------------------------------------------------------------------
# OOXML rendering
# ---------------------------------------------------------------------------

def _run(text: str) -> str:
    return f'<w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def _p(inner: str, style: str | None = None, numbered: bool = False,
       bullet: bool = False) -> str:
    props = ""
    if style:
        props = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>'
    elif bullet or numbered:
        num_id = 1 if bullet else 2
        props = (
            "<w:pPr><w:numPr><w:ilvl w:val=\"0\"/>"
            f"<w:numId w:val=\"{num_id}\"/></w:numPr></w:pPr>"
        )
    return f"<w:p>{props}{inner}</w:p>"


def _paragraph_with_anchors(text: str, anchors: list[tuple[int, int, int]]) -> str:
    """anchors: sorted, non-overlapping (start, end, comment_id) spans.
    Emits runs split exactly at anchor boundaries, each anchor wrapped in
    commentRangeStart/End + a commentReference run."""
    parts: list[str] = []
    pos = 0
    for start, end, cid in anchors:
        if start > pos:
            parts.append(_run(text[pos:start]))
        parts.append(f'<w:commentRangeStart w:id="{cid}"/>')
        parts.append(_run(text[start:end]))
        parts.append(f'<w:commentRangeEnd w:id="{cid}"/>')
        parts.append(
            f'<w:r><w:commentReference w:id="{cid}"/></w:r>'
        )
        pos = end
    if pos < len(text):
        parts.append(_run(text[pos:]))
    return "".join(parts)


def _whole_paragraph_comment(text: str, cids: list[int]) -> str:
    starts = "".join(f'<w:commentRangeStart w:id="{c}"/>' for c in cids)
    ends = "".join(
        f'<w:commentRangeEnd w:id="{c}"/><w:r><w:commentReference w:id="{c}"/></w:r>'
        for c in cids
    )
    return starts + _run(text) + ends


STYLES_XML = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles {W}>
  <w:style w:type="paragraph" w:styleId="Title">
    <w:name w:val="Title"/>
    <w:rPr><w:b/><w:sz w:val="40"/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Heading1">
    <w:name w:val="heading 1"/>
    <w:rPr><w:b/><w:sz w:val="32"/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Heading2">
    <w:name w:val="heading 2"/>
    <w:rPr><w:b/><w:sz w:val="28"/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Heading3">
    <w:name w:val="heading 3"/>
    <w:rPr><w:b/><w:sz w:val="24"/></w:rPr>
  </w:style>
</w:styles>"""

NUMBERING_XML = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:numbering {W}>
  <w:abstractNum w:abstractNumId="0">
    <w:lvl w:ilvl="0"><w:numFmt w:val="bullet"/><w:lvlText w:val="\u2022"/>
      <w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr></w:lvl>
  </w:abstractNum>
  <w:abstractNum w:abstractNumId="1">
    <w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/>
      <w:lvlText w:val="%1."/>
      <w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr></w:lvl>
  </w:abstractNum>
  <w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>
  <w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num>
</w:numbering>"""


def _comments_parts(comments: list[Comment], stamp: str) -> dict[str, str]:
    items, ext, ids, cex = [], [], [], []
    for c in comments:
        para_id = f"{c.cid + 1:08X}"
        items.append(
            f'<w:comment w:id="{c.cid}" w:author="{AUTHOR}" '
            f'w:date="{stamp}" w:initials="{INITIALS}">'
            f'<w:p w14:paraId="{para_id}" '
            'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml">'
            f"{_run(c.text)}</w:p></w:comment>"
        )
        ext.append(f'<w15:commentEx w15:paraId="{para_id}" w15:done="0"/>')
        ids.append(
            f'<w16cid:commentId w16cid:paraId="{para_id}" '
            f'w16cid:durableId="{c.cid + 1}"/>'
        )
        cex.append(
            f'<w16cex:commentExtensible w16cex:durableId="{c.cid + 1}" '
            f'w16cex:dateUtc="{stamp}"/>'
        )
    return {
        "word/comments.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f"<w:comments {W}>{''.join(items)}</w:comments>"
        ),
        "word/commentsExtended.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f"<w15:commentsEx {W15}>{''.join(ext)}</w15:commentsEx>"
        ),
        "word/commentsIds.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f"<w16cid:commentsIds {W16CID}>{''.join(ids)}</w16cid:commentsIds>"
        ),
        "word/commentsExtensible.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f"<w16cex:commentsExtensible {W16CEX}>"
            f"{''.join(cex)}</w16cex:commentsExtensible>"
        ),
    }


CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
  <Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>
  <Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>
  <Override PartName="/word/commentsExtended.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.commentsExtended+xml"/>
  <Override PartName="/word/commentsIds.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.commentsIds+xml"/>
  <Override PartName="/word/commentsExtensible.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.commentsExtensible+xml"/>
</Types>"""

ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>
  <Relationship Id="rId4" Type="http://schemas.microsoft.com/office/2011/relationships/commentsExtended" Target="commentsExtended.xml"/>
  <Relationship Id="rId5" Type="http://schemas.microsoft.com/office/2016/09/relationships/commentsIds" Target="commentsIds.xml"/>
  <Relationship Id="rId6" Type="http://schemas.microsoft.com/office/2018/08/relationships/commentsExtensible" Target="commentsExtensible.xml"/>
</Relationships>"""


# ---------------------------------------------------------------------------
# The main assembly
# ---------------------------------------------------------------------------

def annotate(md_path: Path, findings_doc: dict, out_path: Path) -> AnnotateResult:
    md = Path(md_path).read_text(encoding="utf-8")
    blocks = parse_markdown(md)
    findings = list(findings_doc.get("findings", []))
    verification = findings_doc.get("verification", {})
    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    comments: list[Comment] = []
    next_id = 0

    def new_comment(text: str) -> int:
        nonlocal next_id
        comments.append(Comment(next_id, text))
        next_id += 1
        return next_id - 1

    # --- plan anchor placement -------------------------------------------
    # per-block: list of (start, end, cid); plus per-block whole-paragraph cids
    span_plan: dict[int, list[tuple[int, int, int]]] = {}
    para_plan: dict[int, list[int]] = {}
    anchored = fallback = 0
    unanchored: list[dict] = []

    for f in findings:
        anchor = (f.get("anchor") or "").strip()
        placed = False
        if anchor:
            for i, b in enumerate(blocks):
                start = b.text.find(anchor)
                if start < 0:
                    continue
                end = start + len(anchor)
                spans = span_plan.setdefault(i, [])
                if any(not (end <= s or start >= e) for s, e, _ in spans):
                    # overlaps an existing anchor -> whole-paragraph fallback
                    cid = new_comment(_comment_body(f))
                    para_plan.setdefault(i, []).append(cid)
                    fallback += 1
                else:
                    cid = new_comment(_comment_body(f))
                    spans.append((start, end, cid))
                    anchored += 1
                placed = True
                break
        if not placed:
            unanchored.append(f)

    # --- summary comment + unanchored roll-up on the title line ----------
    title_idx = next(
        (i for i, b in enumerate(blocks) if b.kind in ("h1", "h2")), 0
    ) if blocks else None

    summary = (
        f"Automated first-pass review by {AUTHOR}. "
        f"Verification: {verification.get('raised', len(findings))} raised, "
        f"{verification.get('verified', '?')} verified, "
        f"{verification.get('dropped', '?')} dropped. "
        f"Run: {stamp}. Every comment cites an 800-53 control; a human must "
        "confirm each finding before any edit is applied."
    )
    title_cids = [new_comment(summary)]
    for f in unanchored:
        title_cids.append(
            new_comment("[unanchored — clause not located] " + _comment_body(f))
        )
    if title_idx is not None:
        para_plan.setdefault(title_idx, []).extend(title_cids)

    # --- render blocks ----------------------------------------------------
    body: list[str] = []
    for i, b in enumerate(blocks):
        spans = sorted(span_plan.get(i, []))
        para_cids = para_plan.get(i, [])
        if spans and para_cids:
            inner = (
                "".join(f'<w:commentRangeStart w:id="{c}"/>' for c in para_cids)
                + _paragraph_with_anchors(b.text, spans)
                + "".join(
                    f'<w:commentRangeEnd w:id="{c}"/>'
                    f'<w:r><w:commentReference w:id="{c}"/></w:r>'
                    for c in para_cids
                )
            )
        elif spans:
            inner = _paragraph_with_anchors(b.text, spans)
        elif para_cids:
            inner = _whole_paragraph_comment(b.text, para_cids)
        else:
            inner = _run(b.text)

        style = {"h1": "Heading1", "h2": "Heading2", "h3": "Heading3"}.get(b.kind)
        body.append(
            _p(inner, style=style, bullet=(b.kind == "bullet"),
               numbered=(b.kind == "number"))
        )

    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f"<w:document {W}><w:body>{''.join(body)}"
        "<w:sectPr><w:pgSz w:w=\"12240\" w:h=\"15840\"/></w:sectPr>"
        "</w:body></w:document>"
    )

    parts = {
        "[Content_Types].xml": CONTENT_TYPES,
        "_rels/.rels": ROOT_RELS,
        "word/document.xml": document,
        "word/_rels/document.xml.rels": DOC_RELS,
        "word/styles.xml": STYLES_XML,
        "word/numbering.xml": NUMBERING_XML,
        **_comments_parts(comments, stamp),
    }

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in parts.items():
            z.writestr(name, content)

    return AnnotateResult(
        docx_path=out_path,
        total=len(findings),
        anchored=anchored,
        fallback_paragraph=fallback,
        unanchored=len(unanchored),
        unanchored_controls=[f.get("control", "?") for f in unanchored],
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("working_copy", type=Path, help="markdown working copy")
    ap.add_argument("findings", type=Path, help="verified findings JSON")
    ap.add_argument("-o", "--out", type=Path, default=None)
    args = ap.parse_args()

    out = args.out or args.working_copy.with_suffix("").with_suffix("")
    if args.out is None:
        out = args.working_copy.parent / (
            args.working_copy.stem + ".reviewed.docx"
        )

    findings_doc = json.loads(args.findings.read_text(encoding="utf-8"))
    r = annotate(args.working_copy, findings_doc, out)
    print(f"wrote      : {r.docx_path}")
    print(f"findings   : {r.total}")
    print(f"anchored   : {r.anchored} exact, {r.fallback_paragraph} paragraph-level")
    if r.unanchored:
        print(f"unanchored : {r.unanchored} -> attached to title "
              f"({', '.join(r.unanchored_controls)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

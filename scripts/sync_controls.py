#!/usr/bin/env python3
"""
sync_controls.py — build a version-pinned control index from the FedRAMP 2026
markdown catalog (github.com/FedRAMP/2026-markdown, reference/controls/).

The reviewer and verify_citations.py read the generated index, never the raw
markdown, so every review is reproducible and stamped with the catalog version.

Usage:
    python sync_controls.py <path-to/reference/controls> -o standards/controls-index.json
"""

import argparse
import datetime
import json
import re
from pathlib import Path

# Heading forms:
#   ## AC-01 (Policy and Procedures) { #ac-01 }
#   ## AC-02 (03) (Disable Accounts) { #ac-02-03 }
HEADING = re.compile(
    r"^## ([A-Z]{2})-(\d+)(?: \((\d+)\))? \((.+?)\) \{ #([a-z0-9-]+) \}\s*$"
)
FAMILY_H1 = re.compile(r"^# (.+?) \(([A-Z]{2})\)\s*$")
CLASS_TAG = re.compile(r"subset-applicability__tag\">(Class [BCD])</span>")
CATALOG_VER = re.compile(r"\*\*Catalog version:\*\*\s*([\d.]+)")
OSCAL_VER = re.compile(r"\*\*OSCAL version:\*\*\s*([\d.]+)")
LAST_MOD = re.compile(r"\*\*Catalog last modified:\*\*\s*(.+?)\s*$")
NO_GUIDANCE = "does not have additional FedRAMP guidance"

# FedRAMP 2026 Class labels map back to the traditional Rev 5 baselines.
CLASS_TO_BASELINE = {"Class B": "low", "Class C": "moderate", "Class D": "high"}


def canonical_id(family: str, number: str, enhancement: str | None) -> str:
    """AC, 02, 03 -> 'AC-2(3)'  |  AC, 01, None -> 'AC-1' (strip zero-padding)."""
    base = f"{family}-{int(number)}"
    return f"{base}({int(enhancement)})" if enhancement else base


def parse_family_file(path: Path) -> tuple[dict, list[dict]]:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()

    family = {"name": None, "id": None}
    meta = {}
    for line in lines[:40]:
        if m := FAMILY_H1.match(line):
            family = {"name": m.group(1), "id": m.group(2)}
        if m := CATALOG_VER.search(line):
            meta["catalog_version"] = m.group(1)
        if m := OSCAL_VER.search(line):
            meta["oscal_version"] = m.group(1)
        if m := LAST_MOD.search(line):
            meta["catalog_last_modified"] = m.group(1)

    # Split the file into per-control segments so we can scan each control's block.
    controls = []
    heading_idxs = [i for i, ln in enumerate(lines) if HEADING.match(ln)]
    for pos, start in enumerate(heading_idxs):
        end = heading_idxs[pos + 1] if pos + 1 < len(heading_idxs) else len(lines)
        block = "\n".join(lines[start:end])
        m = HEADING.match(lines[start])
        fam, num, enh, name, anchor = m.groups()
        baselines = sorted(
            {CLASS_TO_BASELINE[t] for t in CLASS_TAG.findall(block)},
            key=["low", "moderate", "high"].index,
        )
        controls.append(
            {
                "id": canonical_id(fam, num, enh),
                "family": fam,
                "name": name,
                "anchor": anchor,
                "is_enhancement": enh is not None,
                "baselines": baselines,
                "has_fedramp_guidance": NO_GUIDANCE not in block,
                "file": path.name,
            }
        )
    return {"family": family, "meta": meta}, controls


def build_index(controls_dir: Path, source_meta: dict) -> dict:
    families = {}
    all_controls = {}
    catalog_meta = {}

    for md in sorted(controls_dir.glob("*.md")):
        if md.name == "index.md":
            continue
        info, controls = parse_family_file(md)
        catalog_meta.update({k: v for k, v in info["meta"].items() if v})
        fam_id = info["family"]["id"]
        if fam_id:
            families[fam_id] = {
                "name": info["family"]["name"],
                "count": len(controls),
            }
        for c in controls:
            all_controls[c["id"]] = c

    valid_ids = sorted(all_controls.keys(), key=_sort_key)
    baseline_index = {"low": [], "moderate": [], "high": []}
    for cid, c in all_controls.items():
        for b in c["baselines"]:
            baseline_index[b].append(cid)
    for b in baseline_index:
        baseline_index[b].sort(key=_sort_key)

    return {
        "source": {
            "repo": "FedRAMP/2026-markdown",
            "path": "reference/controls",
            **catalog_meta,
            **source_meta,
            "synced_at": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        },
        "families": families,
        "controls": all_controls,
        "valid_ids": valid_ids,
        "baseline_index": baseline_index,
    }


def _sort_key(cid: str):
    m = re.match(r"([A-Z]{2})-(\d+)(?:\((\d+)\))?", cid)
    fam, num, enh = m.group(1), int(m.group(2)), int(m.group(3) or 0)
    return (fam, num, enh)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("controls_dir", type=Path, help="path to reference/controls")
    ap.add_argument("-o", "--out", type=Path, default=Path("controls-index.json"))
    ap.add_argument("--source-commit", default=None, help="upstream commit SHA for provenance")
    args = ap.parse_args()

    source_meta = {}
    if args.source_commit:
        source_meta["source_commit"] = args.source_commit

    index = build_index(args.controls_dir, source_meta)
    args.out.write_text(json.dumps(index, indent=2), encoding="utf-8")

    fams = index["families"]
    print(f"Catalog version : {index['source'].get('catalog_version')}")
    print(f"OSCAL version   : {index['source'].get('oscal_version')}")
    print(f"Last modified   : {index['source'].get('catalog_last_modified')}")
    print(f"Families        : {len(fams)}")
    print(f"Total controls  : {len(index['valid_ids'])}")
    print(f"  Low (Class B)      : {len(index['baseline_index']['low'])}")
    print(f"  Moderate (Class C) : {len(index['baseline_index']['moderate'])}")
    print(f"  High (Class D)     : {len(index['baseline_index']['high'])}")
    print(f"Wrote           : {args.out}")


if __name__ == "__main__":
    main()

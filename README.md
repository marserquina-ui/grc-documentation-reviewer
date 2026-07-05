# GRC Documentation Reviewer — NIST 800-53 Rev 5 & FedRAMP

### An AI-Assisted Policy-to-Control Alignment Agent for Federal Cloud Compliance

![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![Claude Code](https://img.shields.io/badge/runtime-Claude%20Code-purple)
![NIST 800-53 Rev 5](https://img.shields.io/badge/catalog-NIST%20800--53%20Rev%205-navy)
![Human-in-the-loop](https://img.shields.io/badge/review-human--in--the--loop-teal)

A tool for automating first-pass policy reviews against the federal control catalog. It ingests a policy from a Google Drive folder, checks it against the **NIST SP 800-53 Rev 5** controls that are in scope for your **FedRAMP** baseline, and produces a marked-up copy of the document plus a structured, citation-verified findings report — every finding traceable to a specific control ID and reviewed by a human before anything is acted on. Use it to build a practical, demonstrable federal-GRC automation portfolio while cutting the manual effort of control-mapping a policy.

> **DISCLAIMER:** This tool produces a *first-pass* review to accelerate a human assessor — it is not a substitute for one, and its output is **not** an authorization decision. A FedRAMP authorization requires an accredited third-party assessment organization (3PAO) and an agency Authority to Operate (ATO); nothing here replaces that. The NIST catalog and FedRAMP baselines are public, but actual system documentation you review may be sensitive — handle it accordingly. Confirm the citation guardrail passes before trusting any run, and have a qualified person confirm every finding before it is used as evidence or as the basis for a change.

---

## Framework context (as of 2026)

FedRAMP is mid-modernization, so this project deliberately anchors on the stable ground and treats the rest as a scoping layer:

- **Control catalog — stable.** The reviewer grounds every finding in **NIST 800-53 Rev 5** (latest patch release Rev 5.2.0, Aug 2025). Families and control IDs (AC, AU, IA, SC, SR, …) are unchanged, which makes them a reliable citation target.
- **FedRAMP baseline — the scope filter.** FedRAMP baselines (Low / Moderate / High) are subsets of the 800-53 catalog. This project scopes a review to one baseline; **Moderate** is the default, as it covers most cloud service offerings and CUI workloads.
- **The 2026 transition — acknowledged, not chased.** FedRAMP 20x keeps the same 800-53 Rev 5 baseline but shifts validation toward continuous, machine-readable evidence, and the Consolidated Rules for 2026 relabel the baselines to Classes (Low→Class B, Moderate→Class C, High→Class D). This tool's design — automated, cited, machine-readable output — anticipates that direction rather than the retiring document-heavy model.

---

## Key Benefits

- **Faster control mapping** — turn a manual, hours-long read-through against a 300+ control baseline into a first-pass review measured in minutes.
- **Traceable output** — every finding cites a specific 800-53 control ID (e.g. `AC-2`, `IA-2(1)`) and an anchor phrase in the source, so a reviewer can verify it in seconds instead of taking the model's word for it.
- **No-invention guardrail** — a mechanical citation verifier drops any finding whose control ID or anchor can't be matched to the corpus, so hallucinated controls never reach the report.
- **Federal-GRC expertise development** — build hands-on experience mapping policies to the 800-53 baseline that underpins FedRAMP, CMMC, and most of the federal ecosystem.
- **Alignment with where FedRAMP is going** — cited, machine-readable, continuously-runnable output matches the 20x model of automated validation, not the retiring static-document approach.

## Skills Development Opportunities

1. **800-53 control mapping** — Read a policy and identify which baseline controls it does and doesn't satisfy, including control enhancements.
2. **Baseline scoping** — Understand how Low/Moderate/High baselines tailor the catalog, and scope a review accordingly.
3. **Evidence discipline** — Produce findings that are cited and verifiable rather than asserted, the standard a 3PAO holds evidence to.
4. **Guardrail engineering** — Enforce a "no invention" rule mechanically with a verification script, not just with prompt instructions.
5. **Agent orchestration** — Wire a hosted LLM into a file-in/file-out pipeline triggered by a document drop, with a human review gate.

## About

GRC Policy Reviewer is a corpus-grounded policy assessment agent for federal cloud compliance. It evaluates a policy document against the 800-53 Rev 5 controls in scope for a chosen FedRAMP baseline and flags missing clauses, control gaps, weak wording, and outdated references — then hands a marked-up copy and a structured report back to a human reviewer.

Unlike a generic "ask an LLM to review my policy" prompt, this tool is built around two constraints that make its output usable in a federal-compliance context. First, it only reasons from a **known corpus** — a version-pinned control index built from the official FedRAMP 800-53 catalog — so its scope is auditable and every run is reproducible against a stated catalog version. Second, every finding must survive a **citation verifier** that checks the cited control ID exists in the baseline and the anchor phrase appears verbatim in the policy; anything that can't be matched is dropped before it reaches you. The result is a review you can defend, where each point traces back to a real control and a real line of text.

The project follows a deliberately simple architecture: a Git repository as the source of truth, a `CLAUDE.md` file encoding the reviewer's rules and output schema, a slash command as the interface, and a Google Drive folder as the way documents come in and reviewed copies go out. It is designed to be read, run, and extended — runnable evidence of practical federal-GRC automation skill.

## Compliance Use Case: FedRAMP Authorization & Continuous Monitoring

Well suited to teams preparing a cloud service offering for FedRAMP authorization or maintaining one under continuous monitoring (ConMon). The tool:

- Reviews a policy the moment it lands in a watched Drive folder — no manual kickoff.
- Checks it against the 800-53 controls in the target baseline and flags gaps before a 3PAO ever sees the document.
- Produces a timestamped, citation-verified findings report suitable as a pre-assessment work-product artifact.
- Returns an annotated copy of the policy with inline comments on the exact clauses tied to specific controls.
- Supports the continuous, evidence-generating posture FedRAMP 20x is moving toward — a review you can re-run on every policy change, not once a year.

## Core Features

- **Policy-to-control review** — Checks a policy against the 800-53 Rev 5 controls in scope for a FedRAMP baseline, read from a version-pinned control index.
- **Eight-section structured output** — Every review follows a fixed schema (below), so reports are consistent and diffable.
- **Citation verification** — `verify_citations.py` mechanically enforces the no-invention rule, catching fabricated control IDs, invalid enhancement notation, and unmatched anchor phrases.
- **Annotated document copy** — Generates a `.docx` copy of the original with inline comments anchored to the flagged clauses; opens with comments intact in Google Docs.
- **Google Drive automation** — A folder drop triggers the whole pipeline; the reviewed copy appears in an output folder.
- **Human review gate** — Nothing is treated as final; the output is explicitly a first pass for a person to confirm.

## Key Deliverables

Each run produces:

1. **Structured findings report** (`<policy>.review.md`) — the eight-section review, with every finding tied to an 800-53 control ID.
2. **Annotated policy copy** (`<policy>.reviewed.docx`) — the original text with inline comments on flagged clauses.
3. **Verification summary** — counts of findings raised, verified, and dropped (e.g. `10 findings, 10 verified, 0 dropped`), so the integrity of the run is visible at a glance.

---

## Architecture

The pipeline is a single Google Drive in/out loop for the document, crossed by a separate, slower-moving path that ingests the control catalog into a version-pinned index. The reviewer and guardrail read that index — they never touch the FedRAMP repo at review time — which is what keeps every run reproducible. The orchestrator and the catalog-sync step are the only new components; the agent core is reused unchanged.

```mermaid
flowchart TD
    A["Google Drive — inbox folder<br/>(drop policy here)"] --> B["Orchestrator<br/>detect · export · invoke"]
    B --> C["GRC Policy Reviewer<br/>reads scoped control text"]
    C --> D["Citation guardrail<br/>verify_citations.py"]
    D --> E["Review output<br/>annotated .docx + report.md"]
    E --> F["Google Drive — reviewed folder<br/>(copy + feedback)"]

    U["FedRAMP/2026-markdown<br/>upstream catalog"] --> V["Vendored snapshot<br/>pinned in Git"]
    V --> S["sync_controls.py"]
    S --> X["controls-index.json<br/>valid IDs + baselines + version"]
    X --> C
    X --> D
```

The left branch (`U → V → S → X`) is the reference set. It runs on its own clock — refreshed only when NIST or FedRAMP publishes an update — and connects to the document pipeline at exactly two nodes: the reviewer (scoped control text) and the guardrail (valid-ID set).

**How the pieces map to responsibilities:**

| Component | Role |
|---|---|
| Inbox folder (Drive) | Where a reviewer drops a policy to be reviewed |
| Orchestrator | Detects the new file, exports it to markdown, invokes the reviewer, uploads the result |
| Reference set (`controls-index.json`) | A version-pinned index built from the vendored FedRAMP 800-53 catalog; supplies the reviewer's scoped control text and the guardrail's valid-ID set |
| GRC Policy Reviewer | The Claude Code agent that reads the policy and produces the eight-section review |
| Citation guardrail | Drops any finding whose control ID or anchor can't be matched to the corpus |
| Reviewed folder (Drive) | Where the annotated copy and report land for human review |

### Repository structure

```
grc-reviewer/
├── CLAUDE.md                             # Reviewer rules + 8-section output schema
├── manifest.yaml                         # Policy → baseline + families → control-index scope
├── .claude/
│   └── commands/
│       └── review.md                     # The /review slash command
├── scripts/
│   ├── verify_citations.py               # No-invention guardrail (reads valid_ids)
│   └── sync_controls.py                  # Build controls-index.json from the FedRAMP catalog
├── standards/
│   ├── fedramp-2026/                      # Vendored FedRAMP 800-53 catalog (pinned snapshot)
│   │   └── reference/controls/*.md        #   one markdown file per control family
│   └── controls-index.json               # Generated: valid IDs + baseline scoping + catalog version
├── policies/
│   ├── access-control-policy.md          # Sample policy with seeded weaknesses (test fixture)
│   └── incoming/                         # Exported policies land here for review
└── orchestrator/                         # Google Drive automation (the only new component)
    ├── auth.py                           # Drive API OAuth handshake
    ├── watch.py                          # Detect new files in the inbox folder
    ├── export.py                         # Export a Drive doc to markdown
    ├── annotate.py                       # Build the annotated .docx copy
    ├── upload.py                         # Write results back to the reviewed folder
    ├── run.py                            # Single-shot: process one new file end to end
    ├── credentials.json                  # OAuth client (gitignored)
    └── token.json                        # Cached auth token (gitignored)
```

### The eight-section output schema

Every review returns exactly these sections, defined in `CLAUDE.md`:

1. **Scope + Baseline** — which policy was reviewed, which FedRAMP baseline, and which 800-53 control families were in scope.
2. **Executive Summary** — a short, plain-language overview of the policy's state.
3. **Missing Clauses** — required control content the policy omits entirely.
4. **Control Gaps** — controls the policy addresses only partially, including missing enhancements.
5. **Weak Wordings** — vague or unenforceable language ("should" where "must" is required, undefined intervals, etc.).
6. **Outdated References** — references to superseded control numbering, revisions, or FedRAMP guidance.
7. **Recommended Edits** — concrete suggested wording, tied to the gaps above.
8. **Open Questions** — items a human reviewer must resolve because the corpus doesn't settle them (e.g. an organization-defined parameter).

---

## Prerequisites

- **Python 3.11+** (`python3 --version`).
- **Git** — the repository is the source of truth for all corpus files and output.
- **Claude Code**, authenticated via a Claude Pro or Max subscription. This is the agent runtime and model; the reviewer runs through it, so no separate API key is required for the review step.
- **A Google account** with Drive, and permission to create an OAuth client in Google Cloud (for the automation step only — the manual review works without it).
- **Two Google Drive folders**, one for incoming policies and one for reviewed output.

---

## Setup Guide

End-to-end setup takes about 20 minutes. The core review works after Step 4; Steps 5–8 add the Google Drive automation. Do the steps in order and confirm each one before moving on.

### Step 1. Check prerequisites

```bash
python3 --version          # expect 3.11+
git --version
claude --version           # confirm Claude Code is installed and authenticated
```

### Step 2. Prepare the repository

```bash
git clone <your-repo-url> grc-reviewer
cd grc-reviewer
```

Confirm the corpus is present: the vendored FedRAMP catalog under `standards/fedramp-2026/`, and a `manifest.yaml` mapping the policy type you'll review to a baseline and families. (See the Development Guide for how to vendor and pin the catalog if it isn't there yet.)

### Step 3. Build the control index and set scope

The reviewer never reads the FedRAMP catalog directly — it reads a version-pinned index. Build it once from the vendored catalog:

```bash
python scripts/sync_controls.py standards/fedramp-2026/reference/controls \
  -o standards/controls-index.json
# -> 20 families, 1,014 controls, catalog v5.2.0
```

`manifest.yaml` then defines scope by pointing at that index plus a baseline and the relevant families:

```yaml
policies:
  access-control-policy:
    baseline: moderate            # FedRAMP Moderate (Class C under the 2026 Consolidated Rules)
    families: [AC, IA]            # narrow to the families this policy covers
    controls_index: standards/controls-index.json
```

To review against a different baseline, change `baseline` — the reviewer inherits that baseline's control set from the index. To widen scope, add families. You never touch the agent logic; scope lives entirely in the data.

### Step 4. Run your first review manually

Validate the core before automating anything. The repository ships with a sample policy containing deliberately seeded weaknesses (`policies/access-control-policy.md`) — a known-answer test fixture.

```bash
claude
> /review policies/access-control-policy.md
```

Then run the guardrail:

```bash
python scripts/verify_citations.py policies/access-control-policy.review.md
```

**Confirmation check:** you get a review with all eight sections, and the verifier reports something like `10 findings, 10 verified, 0 dropped`. If findings are dropped, the verifier is doing its job — inspect which control ID or anchor failed to match. Once this passes, the core is working and you can automate it.

### Step 5. Set up Google Drive API access

In the [Google Cloud Console](https://console.cloud.google.com):

1. Create or select a project.
2. **APIs & Services → Library →** enable the **Google Drive API**.
3. **APIs & Services → OAuth consent screen →** choose **External**, fill in the app name and your email, and add your own account as a **Test user** (testing mode is fine — this never needs publishing).
4. **APIs & Services → Credentials → Create credentials → OAuth client ID → Desktop app.** Download the JSON to `orchestrator/credentials.json`.

Install the client libraries and lock down secrets:

```bash
cd orchestrator
python -m venv .venv && source .venv/bin/activate
pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib python-docx
printf 'credentials.json\ntoken.json\n.venv/\n' > .gitignore
python auth.py            # first run opens a browser for the OAuth handshake
```

**Confirmation check:** `auth.py` prints a handful of filenames from your Drive and writes `token.json`.

### Step 6. Configure the inbox and reviewed folders

Create two folders in Drive ("GRC-Inbox" and "GRC-Reviewed"), and record their folder IDs (the string after `folders/` in the URL) as environment variables:

```bash
export GRC_INBOX_FOLDER_ID="<inbox-folder-id>"
export GRC_REVIEWED_FOLDER_ID="<reviewed-folder-id>"
```

### Step 7. Run the orchestrator once (single-shot)

Drop the sample policy into the inbox folder, then process exactly one new file end to end:

```bash
python run.py --once
```

This detects the new file, exports it to markdown into `policies/incoming/`, invokes the reviewer headless, runs the citation guardrail, builds the annotated copy, and uploads both artifacts to the reviewed folder.

**Confirmation check:** an annotated `.docx` and a `.review.md` appear in your GRC-Reviewed folder, and the run log shows the same verified/dropped counts you saw in Step 4.

### Step 8. Run it unattended (watch loop)

Once the single-shot path is solid, run it as a loop that polls the inbox on an interval:

```bash
python run.py --watch --interval 300      # check every 5 minutes
```

Now any policy dropped into the inbox is reviewed automatically, hands-off.

---

## How It Works

### The policy is never edited in place

The source policy is never modified. Each run produces a *copy with feedback overlaid*, and every suggested edit stays a suggestion until a human applies it. What the pipeline calls an "update" is a trail of derived artifacts, not a mutation of the original:

```
Google Doc (inbox)
  → normalized markdown working copy   (policies/incoming/)
  → findings report                    (<policy>.review.md, unverified)
  → verified findings report           (guardrail drops unmatched findings)
  → annotated copy                     (original text + comment overlay, <policy>.reviewed.docx)
  → uploaded reviewed copy             (Drive reviewed folder)
```

### Step by step, mapped to the architecture

1. **Load / trigger — Inbox folder.** A policy is dropped into the Drive inbox. Nothing is changed yet; this is only the signal that a review is wanted.
2. **Detect — Orchestrator.** The orchestrator notices the new file via the Drive API. Content is still untouched.
3. **Export & normalize — Orchestrator.** The doc is exported to markdown (`files.export`) and written to `policies/incoming/`. This is the moment the policy is truly *loaded*: a normalized, read-only working copy that is the fixed subject of this run. The Drive original is untouched from here on.
4. **Resolve scope — Orchestrator, reading the catalog side.** The orchestrator reads this policy's `baseline` and `families` from `manifest.yaml` and pulls the matching control set out of `controls-index.json`. **First overlay point from the catalog:** the reviewer's input list is assembled here.
5. **Generate the review — GRC Policy Reviewer.** The reviewer walks the scoped control list against the working copy and produces `<policy>.review.md` — the eight sections, each finding tagged with a control ID and an anchor phrase. The policy is read, not written; the "update" so far is a *separate* findings file.
6. **Verify — Citation guardrail, reading the catalog side.** `verify_citations.py` checks each finding's control ID against `valid_ids` and its anchor phrase against the working copy, dropping anything unmatched. **Second overlay point from the catalog.** Output: a verified review plus `raised / verified / dropped` counts.
7. **Apply the overlay — Review output.** The original text and the verified findings combine: the annotator inserts inline comments anchored to each flagged clause, producing `<policy>.reviewed.docx` plus the structured report. This is the step that most literally "updates" the document — but as a commented copy, with Recommended Edits written into comments as *proposed* wording, not silently applied.
8. **Return — Reviewed folder.** Both artifacts upload to the Drive reviewed folder. A human opens the annotated copy, accepts or rejects each comment, and applies edits by hand. **That human action is the only point where the policy's actual content changes.**

The document flow (steps 1–3, 5, 7–8) runs down one side of the architecture; the catalog touches it exactly twice — step 4 (what to check) and step 6 (what may be cited). The catalog never edits the policy; it only bounds and validates the review.

### Overlay mode: comments vs. redline

By default the annotated copy is **comment-overlay**: suggestions ride alongside the original text and a human does the editing. An optional **redline mode** (`--redline`) emits a second copy with the Recommended Edits applied as tracked changes, so a reviewer accepts or rejects rather than retypes. Redline demos well but is higher-risk — the tool is now proposing exact policy language a human must scrutinize harder — so it is always an explicit opt-in, never the default.

---

## Sample Output

For the seeded sample policy, scoped to FedRAMP Moderate, an abbreviated report looks like:

```markdown
# Policy Review — Access Control Policy

## 1. Scope + Baseline
Reviewed: policies/access-control-policy.md
Baseline: FedRAMP Moderate (Class C)
Control families in scope: AC (Access Control), IA (Identification and Authentication)

## 2. Executive Summary
The policy establishes access control intent but leaves several baseline
requirements undefined. Account management lacks the automation the Moderate
baseline expects, least privilege is stated without enforcement, and MFA is
not required for privileged access. Three findings concern enforceability
language rather than missing content.

## 3. Missing Clauses
- No requirement to automatically disable inactive accounts.
  Control: AC-2(3) · Anchor: "inactive accounts"

## 4. Control Gaps
- Least privilege is asserted but privileged-function use is not logged.
  Control: AC-6(9) · Anchor: "least privilege"

## 5. Weak Wordings
- "Access should be removed promptly upon termination" — "should" is not
  enforceable and "promptly" has no defined interval.
  Control: AC-2 · Anchor: "removed promptly upon termination"

## 6. Outdated References
- References "800-53 Rev 4" control numbering; scope is Rev 5.
  Anchor: "per NIST 800-53 Rev 4"

## 7. Recommended Edits
- Replace "should be removed promptly" with "must be disabled within the
  organization-defined period (see AC-2) of termination."
- Add a clause requiring MFA for privileged accounts to satisfy IA-2(1).

## 8. Open Questions
- What is the organization-defined disablement period for AC-2? The corpus
  does not specify one; a reviewer must supply the baseline parameter.

---
Verification: 10 findings, 10 verified, 0 dropped.
```

Each finding carries an 800-53 control ID (including enhancement notation like `AC-2(3)` or `IA-2(1)`) and an anchor phrase — the two things the citation verifier checks — so a reviewer can locate and confirm every point in the source.

---

## The No-Invention Guardrail

The single most important design choice in this project is that the no-invention rule is enforced **mechanically, not by prompting alone.**

`verify_citations.py` takes the review output and, for each finding, checks two things against the corpus: that the cited control ID (and any enhancement, e.g. `AC-2(3)`) exists in the control index's `valid_ids` set, and that the anchor phrase appears verbatim in the policy under review. A finding that fails either check is dropped and counted, rather than being trusted. In testing against fixtures with deliberately fabricated control IDs and invented anchor phrases, the verifier correctly caught and removed them.

The 800-53 control-ID scheme actually makes this *cleaner* than a prose framework: IDs follow a well-defined pattern (`FAMILY-NUMBER` with optional `(ENHANCEMENT)`), so the verifier can reject malformed or non-existent citations with high precision. This is what lets the output be used in a federal-compliance setting: a reviewer isn't asked to trust the model, only to confirm citations the tool has already proven point at a real control.

---

## Development Guide

### Change scope, or refresh the catalog

Scope changes never touch the agent logic — they are manifest edits:

1. To cover another family, add it to `families` in `manifest.yaml` (e.g. `[AC, IA, AU]`). To change rigor, change `baseline`.
2. Re-run the review; the reviewer inherits the new scoped set from `controls-index.json`.

When NIST or FedRAMP publishes a catalog update:

1. Refresh the vendored snapshot under `standards/fedramp-2026/` (re-pull or re-copy), recording the upstream commit for provenance — the source repo's `_sources.json` gives you the exact SHA.
2. Re-run `python scripts/sync_controls.py …` to regenerate `controls-index.json`.
3. Review the Git diff — catalog changes show up as reviewable history, which is itself audit evidence.

No changes to the agent logic are needed — scope and catalog both live in the data.

### Add a new command

New capabilities are added as slash commands under `.claude/commands/`, following the pattern of `review.md`. Candidates on the roadmap below each become their own command file.

---

## Troubleshooting

- **Google Doc content isn't exported / the local file is tiny.** A native Google Doc synced to disk is only a `.gdoc` pointer, not the text. This is why the orchestrator exports through the Drive API (`files.export → text/markdown`) rather than reading the synced file directly. If content is missing, confirm the export step ran and the file MIME type is a Google Doc.
- **OAuth "app isn't verified" warning.** Expected in testing mode. Continue with the account you added as a test user.
- **`claude` invoked headless does nothing.** Confirm Claude Code is authenticated (`claude --version`) and that the working directory is the repo root so `CLAUDE.md` and `manifest.yaml` load.
- **Findings are being dropped by the verifier.** That is the guardrail working. Open the review, find the dropped finding's control ID or anchor, and check whether it actually exists in the corpus. A drop means the model reached beyond what the baseline supports.
- **A valid control is being dropped as invalid.** Your `controls-index.json` may be stale or scoped to the wrong baseline. Regenerate it with `sync_controls.py`, and confirm the control is in the selected baseline — a High-only (Class D) control won't appear under Moderate.
- **Empty or thin review.** Usually a scope problem — the policy isn't mapped in `manifest.yaml`, its `families` list is too narrow, or the chosen `baseline` excludes the controls the policy covers.

---

## Roadmap

The reviewer is the first of a planned family of federal-GRC automation commands sharing the same architecture (Git as source of truth, `CLAUDE.md` rules, slash-command interface, cited and human-reviewed output):

| Command | Purpose |
|---|---|
| `/monitor` | Continuous control monitoring / config-drift detection (aligned with ConMon and the 20x KSI direction) |
| `/crosswalk` | Control crosswalk generator (800-53 ↔ CSF, ISO 27001, CMMC) |
| `/audit-ready` | Evidence / ConMon freshness checker |
| `/access-review` | User access review packet generator (AC-2 / AC-6 evidence) |
| `/answer` | Security questionnaire auto-responder |
| `/vendor-review` | Supply-chain / vendor reviewer (SR family, newly elevated in Rev 5) |
| `/risk-assess` | Risk register automation (RA family) |
| `/ssp` | System Security Plan control-narrative helper (the federal analog of a Statement of Applicability) |

---

## License

MIT — see the `LICENSE` file. (Adjust if your repository uses a different license.)

## Version

See the `VERSION` file for the current release.

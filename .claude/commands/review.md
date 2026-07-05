Review the policy document at: $ARGUMENTS

Follow the review procedure in CLAUDE.md exactly. In short:

1. Look up this policy's entry in manifest.yaml (match the filename stem);
   read its `baseline` and `families`.
2. Load standards/controls-index.json and build the in-scope control set
   (baseline_index.<baseline>, filtered to those families).
3. Read the policy file completely.
4. Walk the in-scope controls and produce findings per CLAUDE.md's
   eight-section schema and citation format. Cite only in-scope control
   IDs; copy anchors verbatim from the policy; `Anchor: none` only in
   Missing Clauses.
5. WRITE the report to a file: for policy `<dir>/<name>.md`, create
   `<dir>/<name>.review.md`. Then print a one-line summary: how many
   findings you raised, and the report path.

Do not modify the policy file. Do not cite anything not in the index.

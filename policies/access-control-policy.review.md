# Policy Review — Access Control Policy

## 1. Scope + Baseline

- Policy under review: `policies/access-control-policy.md`
- Baseline: FedRAMP **Moderate** (Class C, 2026 Consolidated Rules)
- Families in scope: **AC** (Access Control), **IA** (Identification and
  Authentication)
- Control catalog: NIST SP 800-53 Rev 5, catalog version **5.2.0**
  (`standards/controls-index.json`, source FedRAMP/2026-markdown)

In-scope control set: the 69 AC and IA controls (and enhancements) drawn
from `baseline_index.moderate`. Findings below cite only IDs from that set.

## 2. Executive Summary

The policy establishes the right high-level intentions — manager-approved
provisioning, least privilege, unique credentials, periodic review — but it
does not meet the Moderate baseline as written. Its most consequential gap
is authentication: it relies on username and password alone with no
multi-factor requirement, which Moderate mandates for privileged, network,
and remote access. Several other Moderate-required clauses are absent
entirely (account lockout, system use notification, device lock), and much
of the existing text uses unenforceable language ("should," "promptly,"
"periodically," "operationally convenient") that a 3PAO cannot test against
a defined value. The policy also still cites the withdrawn Rev 4 catalog.
None of the findings below reflect an outright policy error of intent; they
reflect missing specificity and missing controls that must be added before
this document can support a Moderate authorization.

## 3. Missing Clauses

- The policy authenticates users with only a username and password and
  never requires multi-factor authentication. Administrators reach
  production systems and employees connect remotely, so the Moderate
  baseline requires MFA for privileged and network access. No clause
  addresses it.
  Control: IA-2(1) · Anchor: none
- There is no clause governing unsuccessful logon attempts — no lockout
  threshold and no lockout duration. The Moderate baseline requires the
  system to enforce a limit on consecutive failed attempts.
  Control: AC-7 · Anchor: none
- The policy contains no system use notification (login banner) requirement.
  The Moderate baseline requires an approved-use notice to be displayed
  before granting access.
  Control: AC-8 · Anchor: none
- The policy does not require a session/device lock after a period of
  inactivity. The Moderate baseline requires the session to be locked (and
  the display concealed) after an organization-defined idle period.
  Control: AC-11 · Anchor: none

## 4. Control Gaps

- Remote access is permitted via unspecified "approved methods" with no
  requirement to protect the confidentiality and integrity of the remote
  session. The Moderate baseline requires cryptographic protection
  (e.g., FIPS-validated encryption) of remote connections.
  Control: AC-17(2) · Anchor: "remotely using approved methods"
- Password management points to undefined "company complexity standards"
  and otherwise only requires change on suspected compromise. The Moderate
  baseline requires the policy itself to bind composition, and the current
  wording does not establish testable password requirements.
  Control: IA-5(1) · Anchor: "meet company complexity standards"

## 5. Weak Wordings

- "should" is not enforceable and "promptly" has no defined interval. The
  Moderate baseline expects account disablement within a defined period of a
  termination or transfer event, stated as a value the assessor can test.
  Control: AC-2(3) · Anchor: "removed promptly upon termination"
- Permitting shared accounts "where operationally convenient" is not a
  control — it is an open-ended exception. The Moderate baseline requires
  shared/group account use to be restricted to defined conditions with a
  documented justification and compensating monitoring.
  Control: AC-2(9) · Anchor: "used where operationally convenient"
- "as needed" leaves privileged access to production entirely to
  administrator discretion. The Moderate baseline requires privileged
  accounts to be restricted to a defined set of authorized personnel and
  roles, not granted on self-assessed need.
  Control: AC-6(5) · Anchor: "access production systems as needed"
- "periodically" has no defined frequency, so the review commitment is not
  testable. The Moderate baseline requires user privileges to be reviewed
  on a defined recurring schedule.
  Control: AC-6(7) · Anchor: "reviewed periodically by system owners"

## 6. Outdated References

- The policy is scoped to the withdrawn Rev 4 catalog. This review — and
  the applicable FedRAMP baseline — is Rev 5, and the reference should be
  updated so the policy's stated authority matches the controls it must
  satisfy.
  Control: AC-1 · Anchor: "NIST 800-53 Rev 4"

## 7. Recommended Edits

- Authentication: add an explicit MFA requirement, e.g. "All access to
  privileged accounts, all network access, and all remote access require
  multi-factor authentication. Username and password alone are not
  sufficient for these access types."
- Account Management: replace "Access should be removed promptly upon
  termination" with "IT disables accounts within [ORG-DEFINED period,
  e.g. 24 hours] of a termination or role change." State the value.
- Shared accounts: replace the "operationally convenient" allowance with
  "Shared and group accounts are prohibited except where [defined
  condition]; each use requires documented approval, an assigned
  accountable owner, and credential rotation on membership change."
- Unsuccessful logons: add "Accounts are locked after [N] consecutive
  failed logon attempts for [duration / until administrator reset]."
- System use notification: add a clause requiring an approved warning
  banner to be displayed and acknowledged before access is granted.
- Session/device lock: add "Sessions lock after [N] minutes of inactivity
  and require re-authentication to resume."
- Least privilege: replace "as needed" with an enumeration of the roles
  authorized for privileged production access and the approval path.
- Review: replace "periodically" with a stated cadence, e.g. "Access rights
  and privileges are reviewed at least [quarterly] by system owners."
- Remote access: specify the approved methods and require encrypted
  (FIPS-validated) connections plus MFA.
- Purpose: update "NIST 800-53 Rev 4" to "NIST SP 800-53 Rev 5."

## 8. Open Questions

These require organization-defined parameters the corpus cannot supply; the
policy must state each explicit value:

- Account disablement time period following termination/transfer (AC-2(3)).
- Unsuccessful logon attempt threshold and lockout duration (AC-7).
- Session/device lock inactivity interval (AC-11).
- Frequency of access and privilege reviews (AC-6(7)).
- The referenced "company complexity standards" — where the password
  composition, rotation, and reuse requirements are defined, and whether
  that document exists and is in scope (IA-5(1)).
- The specific "approved methods" for remote access and whether they enforce
  encryption and MFA (AC-17(2), IA-2(1)).
- The wording and applicability of the system use notification (AC-8).

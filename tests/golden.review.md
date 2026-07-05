# Policy Review — Access Control Policy

## 1. Scope + Baseline
Reviewed: policies/access-control-policy.md
Baseline: FedRAMP Moderate (Class C)
Families in scope: AC (Access Control), IA (Identification and Authentication)
Catalog: NIST 800-53 Rev 5, index version 5.2.0

## 2. Executive Summary
The policy establishes access control intent but leaves core Moderate-baseline
requirements undefined. Account lifecycle actions lack defined intervals and
automation, privileged activity is not logged, multi-factor authentication is
never required, and several controls are omitted entirely. Most defects are
enforceability problems rather than missing intent.

## 3. Missing Clauses
- No requirement to automatically disable inactive accounts after a defined
  period, which the Moderate baseline expects for account management.
  Control: AC-2(3) · Anchor: none
- The policy contains no separation-of-duties requirement for conflicting
  roles or duties.
  Control: AC-5 · Anchor: none
- There is no limit on consecutive unsuccessful logon attempts or defined
  lockout behavior.
  Control: AC-7 · Anchor: none

## 4. Control Gaps
- Shared accounts are permitted for convenience with no conditions,
  ownership, or monitoring requirements for group credentials.
  Control: AC-2 · Anchor: "used where operationally convenient"
- Administrator access is open-ended and the use of privileged functions is
  not required to be logged.
  Control: AC-6(9) · Anchor: "as needed to perform their duties"
- Authentication is single-factor only; multi-factor authentication is not
  required for privileged access.
  Control: IA-2(1) · Anchor: "a unique username and password"

## 5. Weak Wordings
- "should" is not enforceable and "promptly" has no defined interval for
  disabling access after termination.
  Control: AC-2 · Anchor: "removed promptly upon termination"
- "periodically" is an undefined review interval; the organization-defined
  frequency must be stated.
  Control: AC-2 · Anchor: "reviewed periodically by system owners"
- Remote access methods are unspecified; approved methods and usage
  restrictions must be defined before authorization.
  Control: AC-17 · Anchor: "using approved methods"

## 6. Outdated References
- The policy cites superseded Rev 4 numbering; the review scope and current
  catalog are Rev 5.
  Control: AC-1 · Anchor: "NIST 800-53 Rev 4"

## 7. Recommended Edits
- Replace "should be removed promptly upon termination" with "must be
  disabled within [organization-defined period] of termination."
- Add: "Inactive accounts are automatically disabled after
  [organization-defined period]."
- Add an MFA requirement for privileged accounts, then extend to all users.

## 8. Open Questions
- What are the organization-defined intervals for account disablement,
  inactivity, and access review? The corpus does not supply them.

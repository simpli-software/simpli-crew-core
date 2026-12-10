# Security policy

## Reporting a vulnerability

Please do not open a public issue. Report it privately through GitHub:
**Security tab > Report a vulnerability** (a private security advisory) on this repository.

Include what you found, the steps to reproduce it, the version, and what you think the impact is.
Do not include real secrets or other people's data in the report.

We aim to reply within a few working days. This is a small project, so fix times vary; we will
tell you what we plan to do and credit you in the advisory if you want.

## What counts

The hooks (`plugins/simpli-crew-core/hooks/`) are the part of this project that is meant to
enforce limits: the guard and the scope guard. A way to make them allow something they say they
refuse, or to make them run attacker-controlled code, is a vulnerability.

Known limits are documented in the README under "Limits" (the scope guard is not a sandbox and
does not see what scripts write). Reports about those documented limits are welcome as ordinary
issues, not as vulnerabilities.

## Supported versions

Only the latest release.

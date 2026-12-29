# Source notes

- Primary owner: Victorian Department of Health
- Primary source: https://www.health.vic.gov.au/infectious-diseases/victorian-respiratory-surveillance-report
- Data licence: State of Victoria copyright. Limited copying under the Copyright Act 1968 (Cth).
- Declared outbound hosts: www.health.vic.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The listing publishes fortnightly releases. Select the most recent date across
PDF and Word links and require a matching Word report. Observe the ten-second robots.txt crawl delay.
The 25 December release was available on 24 December with a 23 December
data cut-off. Allow a printed date up to two days ahead with a warning.
Reject future data cut-offs. Warn after 21 days, including during holiday delays. Read each lab coverage percentage separately
and flag missing or conflicting coverage as unknown.
It reads the summary activity headings and dated notification text boxes in
Figures 1, 3 and 6. Missing, unrecognised or conflicting activity headings yield null with a warning. Identical alternate renderings are counted once. All ten
counts and their week ranges must agree. There is one report, without pagination.

The fixture uses factual values from 11 December 2026 in synthetic markup.
Run `python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
for the fixture and a live lookup. The JSON command uses `scripts/provenance.py`.
Exit codes 2–6 indicate bad input, missing Melbourne timezone data, blocked
access, unavailable upstream and changed or inconsistent data respectively.

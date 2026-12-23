# Source notes

- Primary owner: Australian Office of Financial Management
- Primary source: https://www.aofm.gov.au/securities/treasury-bonds
- Data licence: Commonwealth of Australia CC BY 4.0 with exceptions
- Declared outbound hosts: www.aofm.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Each of the three public securities pages linked in SKILL.md has a single
weekly table. Validate its headers, date, security type, ISIN format and
uniqueness, maturity and face value units. Term sheet links are returned
without fetching them. AOFM supplies no independent row count. The 14-day
warning uses Sydney calendar dates and allows two weekly intervals.

Fixtures retain the first and last lines and the corresponding date paragraph
from each 18 December 2026 snapshot. Source: Australian Office of Financial
Management. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py`
for fixture checks and one live bond table.

Exit 2 indicates bad input or no matching line, 3 missing time zone data,
4 refusal or rate limiting, 5 network failure and 6 changed or incomplete data.

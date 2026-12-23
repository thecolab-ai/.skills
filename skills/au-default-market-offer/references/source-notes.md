# Source notes

- Primary owner: Australian Energy Regulator (AER)
- Primary source: https://www.aer.gov.au/industry/retail/default-market-offer
- Data licence: Creative Commons Attribution 4.0 International
- Declared outbound hosts: www.aer.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One page, no paging. Require a consistent effective year and both annual
comparison tables with all five networks before filtering. Keep each
residential benchmark and the common small business usage assumption.
`meta.total` and `returned` are record counts. `complete` confirms both
tables passed these checks. A changed format or stale period is an error.

`meta.latest_data` is the published effective start, separate from the UTC
retrieval timestamp. The source gives local calendar dates. Both July
boundaries use standard time in NSW and Queensland (UTC+10) and South
Australia (UTC+09:30). During the half-hour when the effective years differ
the CLI cannot verify one current period across both tables.

Run `python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
for one live page from this skill folder. `scripts/provenance.py` supplies
the JSON envelopes.

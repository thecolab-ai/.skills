# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/CDEII/CO2EII_SUMMARY_RESULTS.CSV
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-26

Download the current NEMWeb summary once. AEMO's
[CDEII procedures](https://www.aemo.com.au/-/media/files/electricity/nem/settlements_and_payments/settlements/2025/carbon-dioxide-equivalent-intensity-index-procedures.pdf)
describe the sent-out generation and emissions used in this index. Preserve
the published index and zero values. No ratios are recomputed.

`meta.latest_data` is the latest settlement date in the CSV. `issued_at`
comes from the file header. Warn after ten days. Reject future reports
and last settlement dates outside one to nine days before issue.
Require continuous Sunday–Saturday weeks from week 1, a consistent
contract year and the matching file footer count. A billing week query
returns the daily values in date order without aggregating.
`total` counts all data rows before local selection. `complete` describes
the single published file. `skipped_rows` names rejected records and
`skipped` counts them. `missing` lists unavailable date and region pairs
across the whole file, including duplicates. A selection without any
verified records fails.

JSON uses `scripts/provenance.py`. Run `python3 scripts/test_contract.py`
offline (the test clock and fixture issue date move to January for week 1)
and `python3 scripts/smoke_test.py` for a live download.

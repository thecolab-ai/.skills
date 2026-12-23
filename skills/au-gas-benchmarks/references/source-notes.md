# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/GSH/Benchmark_Price/
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

[AEMO GSH data](https://www.aemo.com.au/energy-systems/gas/gas-supply-hub-gsh/data-gsh/daily-gsh-reports)
describes the firm and within-day reports. See the [exchange agreement](https://aemo.com.au/-/media/Files/Gas/Pipeline-Capacity/2019/GSH-Exchange-Agreement.pdf#page=162)
for day-ahead price units. Select the newest serial-numbered ZIP from
the one directory, skipping the parallel web copy. Confirm the CSV
member, issue date, serial, header and footer count. Reject future
timestamps and reports older than 26 hours.

Limit the history to 30 gas days ending one day after the report date.
Earlier market configurations had different location sets. Require all
five current codes for every day in this window and IS_FIRM equal to 1.
`total` is the record count in this window before selection.
`latest_data` is the final gas day. `issued_at` dates the report.
The file cannot establish how each individual benchmark was determined.

JSON uses `scripts/provenance.py`. The offline `scripts/test_contract.py`
uses a shortened directory and two days with the CSV footer recounted.
`scripts/smoke_test.py` checks the latest live ZIP.

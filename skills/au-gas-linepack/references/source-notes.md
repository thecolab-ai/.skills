# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/GBB/GasBBLinepackCapacityAdequacyFuture.CSV
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-26

The [Gas Bulletin Board reports guide](https://www.aemo.com.au/-/media/files/gas/natural_gas_services_bulletin_board/site-content/gbb-documents/guides-and-procedures/guide-to-gas-bulletin-board-reports.pdf)
describes the daily outlook for D to D+2. Read the one NEMWeb file
and check the facility roster observed on 23 December 2026 before
filtering. A complete outlook has one row per listed ID on each of three
consecutive days. Count each facility once per date to identify an
unambiguous three-day window. Short downloads and absent roster IDs require review.
With a damaged row, return verifiable flags and name the skipped rows.
Exclude duplicate ID/day pairs. Confirm the facility name and type on at
least two distinct days in the window. A day with conflicting names or
types cannot confirm that identity.
A filtered miss on a partial file is an error. The date part of GasDate is the gas day.
The clock component repeats across days. It does not establish a
submission time. Warn if the first date precedes today in AEST,
allowing yesterday before 06:00 AEST to accommodate gas day rollover.

`latest_data` is the final outlook day. LastUpdated belongs to each row.
The 48-hour marker is a client warning, not an operator rule. `total`
counts verified facility-day records. `complete` confirms file coverage only.
Unknown facilities and unverifiable data produce errors. JSON uses
`scripts/provenance.py`. Use `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for one complete live download.

A complete CSV header followed by a line ending and no records returns an empty list. Coverage and measurements remain unknown. Malformed files fail validation.
A complete three-day file with no matching flags returns zero rows successfully.
The AEMO excerpt in `no-red.csv` retains four facilities from 27–29 December 2026.
The full file had 156 green and six amber flags across 54 facilities.

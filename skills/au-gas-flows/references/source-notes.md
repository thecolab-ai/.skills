# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/GBB/GasBBPipelineConnectionFlowLast31.CSV
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-26

The [Gas Bulletin Board reports guide](https://www.aemo.com.au/-/media/files/stakeholder_consultation/consultations/gas_consultations/2024/amendments-to-gbb-procedures-for-renewable-gas/decision/guide-to-gas-bulletin-board-reports-v23.pdf#page=20)
defines the pipeline perspective and quality flags. OK indicates metered
data, NIL an operational issue, OOR an out-of-range submission and Not
Available a missing submission. Keep the flag and show null TJ for any
non-OK reading or invalid quantity. Allow five minutes of clock skew.
The omitted count and skipped list identify invalid or conflicting rows across the download by CSV line, pipeline, point and day where available. The report can be revised.

The single Last31 CSV can shrink overnight before the next gas day
appears. At 02:19 AEST on 24 December 2026 it held 29 consecutive gas
days and 600 distinct pipeline, point and direction combinations.
To catch short downloads while allowing roster changes, the parser
requires 28–31 consecutive days and at least 550 combinations across
the window. These are local checks. Warn when the latest gas day is over two
calendar days behind today in AEST. Each lookup compares its
selected day against the points and directions matching all filters in that window. A missing point may
have been inactive. Coverage outside this file is unknown.

`latest_data` is the latest day for the selection. The report's
newest day (`file_latest_day`) may still lack its submissions.
`total` counts verified records on that day before filtering, `file_rows` the
whole download. `complete` requires complete selected readings and no omitted rows. Attribution
and retrieval fields come from `scripts/provenance.py`. Use
`scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

A complete CSV header followed by a line ending and no records returns an empty list. Coverage and measurements remain unknown. Malformed files fail validation.

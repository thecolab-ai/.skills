# Reading the Ministry workbook

- Primary source: https://www.mcert.govt.nz/our-work/local-government/dog-control/dog-control-statistics/
- Authentication: none
- Last verified: 2026-12-23
- Declared outbound hosts: www.mcert.govt.nz

The release page links to an XLSX. Use the raw data sheet and categories A to C. The pivot sheet may show a subset. Exclude the historical “NZ excluding Auckland” subtotal, owner counts, Justice and ACC data.

The year column names the financial year ending 30 June. The notes give the actual snapshot dates. In the JSON envelope from `scripts/provenance.py`, `latest_data` is the latest NDD snapshot across the workbook and `snapshot_nz` identifies the requested one. The workbook release month may reflect updates to other datasets. The CLI rejects future dates and latest snapshots over 450 days old to allow for annual publication lag.

There is no paging. The parser checks row continuity, worksheet dimensions, 67 councils plus the national row, 38 groups and seven counts per group. Before 2017 four breed rows are absent from national totals by breed. Missing rows are never filled with zero. Completeness refers to reading the published sheet, not council reporting.

Use `meta.warnings` even for national results. The 2026 sheet, for example, records zero for Hurunui District. The CLI preserves the Ministry's national count without estimating missing dogs.

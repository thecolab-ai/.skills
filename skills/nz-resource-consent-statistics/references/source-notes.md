# Source notes

- Primary owner: Ministry for the Environment
- Primary source: https://environment.govt.nz/what-government-is-doing/areas-of-work/rma/national-monitoring-system/
- Data licence: CC BY 4.0
- Declared outbound hosts: environment.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the latest linked complete dataset. Verify the period and update date against the Introduction tab. Allow up to two years from the end of the reporting period to accommodate the annual collection and publication lag. The Ministry disclaims any warranty of accuracy or completeness for council-supplied data.

Stream the resource consents tab. Check headings, row numbers, sheet dimensions, reporting years and coverage of 78 councils. There is no paging. Count rows in each council's five independent breakdowns, keeping blank values as Unknown. No descriptions, applicants, identifiers or legal addresses are returned.

The envelope in `scripts/provenance.py` uses `latest_data` for the workbook update date. `source_records` is the row count before council selection. `returned` counts councils in the answer.

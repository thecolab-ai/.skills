# Source notes

- Primary owner: National Road Safety Data Hub
- Primary source: https://datahub.roadsafety.gov.au/driver-behaviour/police-enforcement
- Data licence: No licence provided in the catalogue
- Declared outbound hosts: datahub.roadsafety.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Discover the annual alcohol and drug tests workbook and both positive
test workbooks on each call. Warn after 550 days and check the reference period, then read the second sheet
of each XLSX. Join by year, jurisdiction and metric. Only the published
Yes series for BEST_DETECTION_METHOD is supported. A missing record or
unreadable count remains unknown. Skip conflicting duplicates and damaged
rows, identifying the workbook and row. Reject missing annual series,
unexpected headers, inconsistent workbook years and incomplete downloads.
National counts come directly from the release's two annual tests conducted
tables. The jurisdiction files can have gaps. Do not total them.

The [data dictionary](https://datahub.roadsafety.gov.au/sites/default/files/documents/Road%20safety%20enforcement%20data%20dictionary_0.pdf)
for the December 2026 release describes ACT and Queensland charges as
proxies for positive breath counts, other proxy use and Victorian drug
detection limits. NT drug tests conducted have gaps even when positives
exist. WA breath testing changed during 2020 and 2021.

The department requires Commonwealth attribution and limits CC BY 4.0 to
marked materials. Consult the rights holder for other uses. The offline
sample retains field labels and metric names with synthetic counts.

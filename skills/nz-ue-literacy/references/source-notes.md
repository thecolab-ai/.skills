# Source notes

- Primary owner: New Zealand Qualifications Authority
- Primary source: https://www2.nzqa.govt.nz/ncea/understanding-secondary-quals/university-entrance/literacy-for-ue/
- Data licence: NZQA copyright. See https://www2.nzqa.govt.nz/about-this-site/copyright/
- Declared outbound hosts: www2.nzqa.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the NZQA list page and the linked XLSX file. The page states the
last list update (latest_data) and the worksheet heading states the date
it applies from (list_from). Both are NZ calendar dates. Updates are
irregular. Warn after a year. No status, grades or other lists are read.

Read all populated rows from one worksheet, preserving A to G positions.
Row numbers can skip blank spacers. The source includes a conditional
Scholarship entry without an ID, credits or mode. Reject missing flags,
duplicate IDs, formula cells, extra worksheets and changed headings.
The fixture retains selected reference fields and reconstructs a small
workbook for offline tests. Exit 2 covers unmatched and invalid filters,
4 access refusal, 5 network failure and 6 changed or incomplete input.

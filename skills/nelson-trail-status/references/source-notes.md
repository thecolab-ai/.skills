# Source notes

- Primary owner: Nelson City Council
- Primary source: https://www.nelson.govt.nz/5community/2recreation/cycling-and-walking/trail-status
- Data licence: © Nelson City Council, https://www.nelson.govt.nz/terms-conditions/copyright
- Declared outbound hosts: www.nelson.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read a single HTML table on demand. No cache. The [robots rules](https://www.nelson.govt.nz/robots.txt) allow access with a seven-second delay. A group starts with a cell spanning all three columns. Preserve labels and further information from the same row. The count excludes headings. The fixture uses the table structure with invented names, dates, status combinations and notes.

Page updates depend on changes to trail status. No individual update times or independent row total are given. Flag updates over 30 days old and reject future dates. Exit 2 for invalid filters or no matches, 4 for blocks or rate limits, 5 for unavailable data and 6 for date or format errors.

The total includes skipped data rows. A malformed record or unknown label appears in `meta.skipped` with its group and name or row number. Ambiguous group boundaries and tables with only malformed records fail. A group with no data rows has unknown status. All filters run locally on verified rows.

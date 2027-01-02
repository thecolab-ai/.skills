# Source notes

- Primary owner: Immigration New Zealand, via Figure.NZ
- Primary source: https://figure.nz/table/tFcbPdhfrCfVpfdN
- Data licence: CC BY 4.0
- Declared outbound hosts: figure.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

- Original publisher: Immigration New Zealand (INZ), Refugee and Protection
  Statistics Pack. https://www.immigration.govt.nz/about-us/research-and-statistics/statistics
  answers automated requests with a bot challenge, so this skill does not use it.
- Read from: Figure.NZ, which turned INZ's PDF into a workbook and serves it at
  `/table/<id>/download-source-dataset`. The file name says `.xls`; it is `.xlsx`.
- Current edition: found through `https://figure.nz/search/?query=refugee+and+protection+claims&types=t`,
  whose page carries the results as JSON. Figure.NZ lists only the current edition.
- `/table/<id>/download` (CSV) is not used: it answers HTTP 503 to more than about
  one request a minute.
- Licence: CC BY 4.0, stated on the table. Terms: https://figure.nz/get-involved/our-terms
  ("In all cases original providers must be cited"). `robots.txt`: `Crawl-Delay: 5`.
- Verified 30 December 2026 against the June 2026 pack.

## Layout

One sheet. Sections are found by title, not by row number: "Refugee and
Protection Claims by Nationality", "... Approvals by Nationality" and "... Claims
and Decisions by Financial Year". Each has a header row of years (`2025-26`), and the
nationality tables end at their Total row; a table without one is refused.
The rate is stored as a fraction (0.237) and given here as 23.7 percent.
"Current to 30 June 2026" on the sheet is the end date of the data.

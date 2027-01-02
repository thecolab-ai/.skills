# Source notes

- Page: https://www.customs.govt.nz/information-releases-and-legislation/statistics/passenger-statistics
- The page links one PDF for each year, named like "Air passenger arrivals and departures from
  1 January 2026 to 30 November 2026". The addresses change with each release, so the report is
  found by that text on every run. The page's other PDFs (Covid tests and vaccination checks)
  are not used.
- Each PDF is an information release with its date, notes, then a table: Date (D/MM/YYYY),
  Arrival, Departure, with a total after each month. Older ones print numbers without commas.
- Checked 30 December 2026: all seven reports, 2,526 days from 1 January 2020 to 30 November
  2026, none missing or repeated, and all 83 printed monthly totals equal their daily rows.
- The 2022 report prints the release date 9 January 2022, before the year it covers. The
  answer notes it as a likely misprint.
- 29 April 2020 prints 0 arrivals and 241 departures. The month's total agrees.
- A row that cannot be read, repeats a date or falls outside the report's span is left out,
  counted and named.
- The page's own "Page updated" line (4 August 2025) is older than its newest report, so it is
  not used.
- `scripts/pdf_text.py` is a copy of the reader in `acvm-register-nz`.
- Test reports are built from rows of the real ones, December 2022 and 2025 and January and
  November 2026.

## Declarations

- Primary owner: New Zealand Customs Service
- Primary source: https://www.customs.govt.nz/information-releases-and-legislation/statistics/passenger-statistics
- Data licence: CC BY 4.0
- Declared outbound hosts: www.customs.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

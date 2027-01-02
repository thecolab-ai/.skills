# Source notes

- Owner: Summerfruit New Zealand, the industry body.
- Authentication: none
- Last verified: 2026-12-30
- Only host contacted: `www.summerfruitnz.co.nz`.

## How the reports are found

1. https://www.summerfruitnz.co.nz/industry has a side menu with a link such as "2026-27 Season Reports".
   The newest season is followed. The address (`/industry/2026-season-reports`) changes each year.
2. That page links one PDF for each report, labelled "23 December report".
3. The year comes from the file name (`2026-12-23-...pdf`), or from the season when the file has no date.

## Reading the PDFs

- `scripts/pdf_text.py` is a standard-library reader copied from `acvm-register-nz`, with row and cell
  positions added. Hidden text is ignored and unreadable pages are reported.
- Paragraphs are split where the line spacing grows. Titles, the byline, chart captions and tables are dropped.
- Some figures are set loosely ("158 .6"). Spaces inside a table cell of digits are removed, and a row is
  used only if it has every column.
- A region is attached to a passage when it names the region or one of its stations or towns.

## Traps

- The December 2026 report's heading says "December 2027". File name, listing and text all say 2026.
- In that report the text gives 42-53 mm of rain for Hawke's Bay since 1 November and the table gives
  42.8 to 56 mm. Both are quoted as published.
- The older weekly "NZ market update" pages stopped in March 2025 and are not read.

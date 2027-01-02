# Source notes

- Primary owner: Commerce Commission
- Primary source: https://www.comcom.govt.nz/regulated-industries/telecommunications/register-of-chorus-non-retail-users/
- Eligible persons: https://www.comcom.govt.nz/regulated-industries/telecommunications/register-of-eligible-persons/
- Data licence: CC BY 4.0, third-party material excepted (https://www.comcom.govt.nz/using-our-website/copyright/)
- Declared outbound hosts: www.comcom.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## Structure

Each page links one PDF whose file name changes with each update, so the link is found every
time. robots.txt excludes only /admin, /dev and error pages.

- Chorus register: two columns, 7 pages, 213 entries on 15 December 2026. 30 entries have a
  footnote: 29 restrictions and one earlier name (Lightwire, previously Rural Link).
- Eligible persons: four columns, 4 pages, 40 entries. The heading says "Last updated: April
  2025", the file name says October 2026 and the newest entry is dated 28 October 2026.
- Applications: an HTML table on the Chorus page. It had one blank row on 30 December 2026.

`scripts/pdf_text.py` reads PDFs with the standard library. It is adapted from the reader in
`acvm-register-nz`. Names, statuses and comments can wrap over two lines above and below the
date, and footnote numbers sit just above the name. `scripts/registers.py` joins each line to
the nearest dated row. A line that fits nowhere is counted and named in `skipped_reasons`.

Checked: every row of both registers was read with none skipped, and each restriction names
the same company as its entry.

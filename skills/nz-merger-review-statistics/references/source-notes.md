# Source notes

- Primary owner: Commerce Commission
- Primary source: https://www.comcom.govt.nz/about-us/strategic-planning-and-accountability-reporting/mergers-and-trade-practices-statistics/
- Data licence: CC BY 4.0, third-party material excepted (https://www.comcom.govt.nz/using-our-website/copyright/)
- Declared outbound hosts: www.comcom.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## Structure

The page links two one-page PDFs with undated file names. Both run from 2000/01 to "25/26 HY".
The files do not define HY. The skill reads it as the six months to 31 December.
robots.txt excludes only /admin, /dev and error pages.

`scripts/pdf_text.py` reads PDFs with the standard library. It is adapted from the reader in
`acvm-register-nz` and also gives the position of each cell. The page is turned sideways.
`scripts/tables.py` matches figures to year headings by position. Some rows start later than
2000/01 because the process did not exist, so their figures are matched from the right and the
first one must stand under its heading. A row that does not line up is left out and named.

Checked on 30 December 2026: 16 merger measures and 18 trade practice measures over 26 periods,
none skipped. In every count row the periods add to the published total.

Published oddities, kept as they are:

- Section 67 averages are 0, not N/A, for 2023/24 and 2025/26 HY, when nothing was decided.
- The total for "decision where no SOI/LOI issued" under section 65A is 0, although every
  year is N/A.
- Footnote 4 qualifies the 10 Statements of Issues in 2021/22.

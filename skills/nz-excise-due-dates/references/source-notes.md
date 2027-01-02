# Source notes

- Page: https://www.customs.govt.nz/business/excise/entry-lodgement-timing
- Sitemap: https://www.customs.govt.nz/sitemap (change date only; if it cannot be read the
  dates are still returned, with a note)
- Three collapsible parts hold one table each: "Monthly entry and payment", "Six monthly
  lodgement and payment" and "12 monthly lodgement and payment". Columns are found by heading.
- On 30 December 2026 the monthly table covered July 2026 to June 2027, the six-monthly
  table July 2025 to June 2026 and the 12-monthly table July 2025 to June 2026.
- Known printing errors on that date: the February 2027 entry is printed as due 19 March
  2026 and the April 2027 entry as due 21 May 2026. Both are before the goods are removed.
  They are returned as printed, with a line in `problems` and `meta.notes`.
- A row that cannot be read is left out, counted and named, and `meta.partial` is true. A
  missing calendar is an error if it was asked for, otherwise a note with `meta.partial`.
- The page printed 8 July 2025 as its update date. The sitemap gave 17 August 2026.
- robots.txt (30 December 2026) leaves `/business/` and `/sitemap` open.

## Declarations

- Primary owner: New Zealand Customs Service
- Primary source: https://www.customs.govt.nz/business/excise/entry-lodgement-timing
- Data licence: CC BY 4.0
- Declared outbound hosts: www.customs.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

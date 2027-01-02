# Source notes

- Primary owner: Ministry of Health
- Primary source: https://www.health.govt.nz/regulation-legislation/medicinal-cannabis/information-for-industry/data-on-the-supply-of-unapproved-medicinal-cannabis-products
- Data licence: CC BY 4.0 unless otherwise specified
- Declared outbound hosts: www.health.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## How it works

One page holds a `details` section per year, each with three tables: CBD, THC and both. The year comes from the
section title, the product from the table caption and the month from the heading row.

- Captions for 2025 and 2026 misspell THC as "tetrahydrocannabidiol". Both spellings are read as THC.
- Month headings mix short and long names (`April`, `Sept`). The first three letters are used.
- Early years show a dash for months with no figure. The page does not say whether that means none, so it is
  returned as null with `source_cell: dash`.

On 30 December 2026 all 30 tables (360 month cells, 299 with a figure, 52 dashes and 9 blanks) were read.
An unreadable cell or table is left out, named and marked partial. `stale` appears when the newest month ended
over 230 days ago.

The fixture is four real year sections with styling removed, CC BY 4.0. It holds national totals only.

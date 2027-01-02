# Source notes

- Primary owner: Transport Accident Investigation Commission
- Primary source: https://taic.org.nz/publications?field_publication_type=383
- Declared outbound hosts: taic.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Addresses

- `https://taic.org.nz/publications?field_publication_type=383` lists the reports, 12 a page,
  with `page` counted from zero. The page states the total, which the skill reads up to.
- Each report has a page such as `/publications/recommendations-report-30-june-2026`, which
  links to the PDF. File names change from year to year, so they are always found from the page.
- Robots allows `/publications` and `/sites/default/files/`.

## Reading the PDFs

`scripts/pdf_text.py` is a copy of the standard-library reader in `acvm-register-nz`.
`scripts/report.py` finds agency headings by type size and table cells by their left edge. It
reads the edges from each table's own heading, because they move between tables and years.

Each table comes under a stated total, for example "Number reported on: 21". The skill compares
it with the rows it read and warns when they differ.

## Checked 2026-12-30

All 360 rows of the five reports from June 2022 to June 2026 were read. Every table matched its
stated total except one: the June 2026 rail section says 12 were issued and lists 10.

## Oddities in the source, passed on as printed

- June 2026, CAA: 045/25 is "Accepted" in the table and "Under consideration" in the text.
- June 2026, transport ministry: 003/26 and 003/23 have no status.
- June 2026: the note on 047/25 cites inquiry AO-2013-008. The table says AO-2023-008.
- June 2024, Maritime NZ: some numbers are printed without the leading zero (13/23). The skill
  gives 013/23.
- "Number implemented" does not always match the statuses in the table below it (June 2024,
  CAA: 7 implemented of 3 reported on). The skill does not use it.
- The transport ministry is named Ministry for Cities, Environment, Regions and Transport from
  June 2026.

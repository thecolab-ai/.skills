# Source notes

- Primary owner: New Zealand Customs Service
- Primary source: https://www.customs.govt.nz/travel-to-and-from-new-zealand/border-processing-levies
- Data licence: CC BY 4.0
- Declared outbound hosts: www.customs.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET, no pagination. Read both date headings above the tables and
require adjacent end and start dates. The intervening review statement says
rates are periodically reviewed. No fixed refresh interval is stated.
Use the page update for latest_data and warn when older than 365 days.

Use only the Customs page. Require the Gazette and MPI notes after the
last table and reject extra qualifiers before Performance reports. Keep NZ$ strings and Nil unchanged. Verify
that the displayed components agree with each displayed total. Skip unreadable
or repeated rows and report missing travel categories. A changed header can
invalidate a table. Report the number of source data rows, rows returned and
issues, which may include missing categories and whole tables. No default zero.

Exit 2 on invalid input, 4 on block or rate limit, 5 on fetch failure and 6
for unverifiable common terms, date or structure, or no usable rows.
The trimmed fixture adapts New Zealand Customs Service data under CC BY 4.0.

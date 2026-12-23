# Source notes

- Primary owner: Invercargill City Council
- Primary source: https://www.icc.govt.nz/services/parking/parking-in-the-city
- Data licence: Council copyright. Copying of Council documents allowed. Image restrictions apply.
- Declared outbound hosts: www.icc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET reads all four HTML tables. The first and second must agree on
Zone 1 hours. The lists between the second and third contain the rate
bands and notes. In the last table a charge may span multiple rows.
The council gives no update cadence or as-of date. Outputs flag partial
coverage even when all rows were read. No local cache.

The fixture city.html is a trimmed extract of the four tables, lists and
context, with navigation, formatting and links removed. © Invercargill
City Council, used under https://www.icc.govt.nz/terms-conditions.
Run scripts/test_contract.py offline and scripts/smoke_test.py for one
live check. Exit 2 means invalid topic, 4 blocked or rate limited, 5
upstream unavailable and 6 changed or incomplete page. Treat fees and
hours as unknown on failure.

# Source notes

- Primary owner: Independent Parliamentary Expenses Authority
- Primary source: https://data.gov.au/data/organization/ipea
- Data licence: Creative Commons Attribution 3.0 Australia
- Declared outbound hosts: data.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use the quarter dates to resolve the CKAN package by name, starting with the
July 2022 reporting series. Validate publisher and licence before reading the
active expenses CSV. The [September 2026 release](https://data.gov.au/data/dataset/current-and-former-parliamentarians-expenditure-1-july-to-30-september-2026)
also lists distinct repayments, adjustments, office costs and certifications.
The CLI reads only the expenses file. Historical releases can be revised.

Check the byte size, reporting dates and UniqueId sequence. The
[2025Q3 extract](https://data.gov.au/data/dataset/current-and-former-parliamentarians-expenditure-1-july-to-30-september-2025)
skips from 4089 to 4091. This is the only accepted gap.
Filter the rows before grouping. An office can have several titles and
roles within a quarter. A blank role appears as `Unknown` in its own group,
and a blank electorate is unknown. Use decimal cents
and return only the named categories present. No transaction descriptions
or traveller identities are returned. The fixture trims the columns and
substitutes identities, codes, electorate and amounts.

The [IPEA summary](https://www.ipea.gov.au/reporting/expenditure) explains
the tax exclusions and late invoices. In the September 2026 CSV, one former
member's AUD 279.48 has a Farrer label missing from the summary. Keep that
row when matching the CSV and retain its separate office code.

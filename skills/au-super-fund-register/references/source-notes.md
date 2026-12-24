# Source notes

- Primary owner: Australian Prudential Regulation Authority
- Primary source: https://www.apra.gov.au/registers/list-superannuation-institutions
- Data licence: CC BY 4.0 with APRA exclusions
- Declared outbound hosts: www.apra.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Discover the dated XLSX through the public register. Require the page date and download name to agree. Warn on dates more than 35 days old as a local freshness precaution. No guaranteed update interval assumed.

Check all three sheet dimensions, consecutive rows and headings. Match fund rows to licensees by licence number and verify trustee name, ABN and class. Link products by RSE registration number and verify the fund and trustee identifiers, names and fund type. Keep every distinct product, including employer-specific and material goodwill products. Exclude contacts, addresses and employer fields. The separate ZIP is for institutional use and is not fetched.

The fixture uses the 21 December 2026 APRA workbook under CC BY 4.0. It keeps selected fund, trustee and product fields for three public offer funds, omits some products and removes contact columns from data rows. Tests create a small workbook in memory and inject broken identifiers and dates.

APRA robots.txt excludes /search/ and /search? paths, which this command avoids.

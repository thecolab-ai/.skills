# Source notes

- Primary owner: Australian Government Department of Health, Disability and Ageing
- Primary source: https://www.health.gov.au/resources/publications/average-annual-price-changes-in-private-health-insurance-premiums
- Data licence: Restricted to non-commercial use as described in SKILL.md
- Declared outbound hosts: www.health.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

One GET of the [February 2026 workbook](https://www.health.gov.au/sites/default/files/2026-02/average-annual-price-changes-in-private-health-insurance-premiums_0.xlsx).
The HTML publication page can return a challenge. The spreadsheet is a
public download. The skill does not check the landing page or follow any
embedded links. Recheck the publication date and headers before changing
editions.

Verify the 30 year columns E through AH, numbered insurer rows 2–36,
industry average on row 37, trading name markers and end of report.
Read the selected year's cells as Excel style 0.00% or a literal dash.
The fixture retains layout markers with invented names and values.
No source insurer records are bundled.

Exit 2 for invalid or unknown filters, 4 for blocks or rate limits,
5 for other network failures and 6 for an unverifiable layout, industry
average or unmatched filter in a partial file. Columns C and D describe
the insurer as listed in this edition. Individual unreadable insurer rows
are counted against the 35 expected slots and identified by worksheet row
and name where available.

The health department’s robots.txt does not exclude this workbook or set a crawl delay.

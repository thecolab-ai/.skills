# Source notes

- Primary owner: Northern Territory Government
- Primary source: https://data.nt.gov.au/dataset/wholesale-alcohol-supply-by-quarter-2026
- Data licence: Creative Commons Attribution
- Declared outbound hosts: data.nt.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

For the selected year use the portal's quarterly dataset page, the XLSX download linked from that page and the Data and Notes worksheets. The quarterly series has consistent URLs and headings from 2021. Older datasets and the separate annual series are outside scope. The 2021 page has another resource but only one XLSX download.

Check the workbook period against the selected year, the portal update date and the seven regions expected in each quarter. Compare dates by calendar day in the NT. Historical lookups describe that release, with no inference about the latest available year. Keep source totals even when rounding affects the component sum. Retain regional aggregates only. The workbook prohibits publishing supply by individual licensee.

scripts/provenance.py supplies the output envelope. Exit 2 means invalid input or an unpublished quarter. Exit 4 covers access blocks and rate limits, 5 network failures and 6 changed or unverifiable data. The offline fixture keeps the 2026 column headings, four rows and period note from cell B9. The live smoke test uses the completed 2025 release.

The data.nt.gov.au robots.txt excludes /api/ and asks for ten seconds between requests to the portal.

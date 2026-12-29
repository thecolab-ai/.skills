# Source notes

- Primary owner: NSW Department of Communities and Justice
- Primary source: https://dcj.nsw.gov.au/about-us/families-and-communities-statistics/housing-rent-and-sales/rent-and-sales-report.html
- Data licence: CC BY 4.0 with exceptions
- Declared outbound hosts: dcj.nsw.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Resolve one current quarterly XLSX per requested series from the report
page. DCJ redirects the asset link to the same document without its DAM
prefix. Validate both URL and printed reporting period. On the second
sheet use the statewide LGA block only, where GMR, Greater Sydney and Rings
are all Total. End at Inner Ring to avoid repeating the same areas under
regional filters. Flag missing LGA totals. NSW comes directly from the first Total block.
Read the quartiles and sales mean, and use the exact column headings for
bonds held and published changes. Keep the report's percentage precision.
Use the normalised LGA name, dwelling type and rental bedroom group as a
unique key. Exclude all copies of a duplicate even if one has a damaged
value. Flag a missing statewide Total as incomplete. No external paging.

The skill warns about reports more than 150 days after the rent quarter or
245 days after the sales quarter, allowing for the additional sales lag.
These are local checks. The page date must fall between quarter end and
today. The tests rebuild minimal XLSX parts from selected cells of the
September 2026 rent and June 2026 sales workbooks and trimmed landing
page links, updated 16 December 2026. State of NSW through the Department
of Communities and Justice, https://creativecommons.org/licenses/by/4.0/ .

Invalid or absent LGA exits 2, missing Sydney time zone 3, blocked or
rate limited 4, network failure 5 and incomplete or changed source 6.

DCJ robots.txt permits the report pages and workbook downloads.

# Source notes

- Primary owner: Queensland Department of Justice
- Primary source: https://www.data.qld.gov.au/dataset/total-queensland-gaming-machine-data
- Data licence: CC BY 3.0 AU (state, LGA) or CC BY 4.0 (SA2)
- Declared outbound hosts: www.data.qld.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use one CKAN package_show request and the corresponding public CSV download.
Check resource identity and the catalogue checksum before reading any rows.
No paging. The newest reporting month in the file is latest_data. Reject incomplete or future months and warn if the newest period is over three months old. First observed months were July 2004
for Queensland and LGA, January 2017 for SA2. Only published areas are covered.

The Office of Liquor and Gaming Regulation
[definitions workbook](https://www.data.qld.gov.au/dataset/gaming-machine-data-by-local-government-areas/resource/234afa8f-cb89-4274-89f7-356860432171)
explains operational counts, metered win and withholding for areas with fewer
than five operating sites. A blank can also reflect missing data. No reason is
inferred. The Department cautions that figures can change without notice.

Fixtures trim and normalise line endings of the three CSVs listed in SKILL.md
under their respective attribution licences. Compared November 2026 rows for
Queensland, Brisbane LGA and East Brisbane SA2 against the portal data viewer API.

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.

A checksum-verified file with a header and no rows exits 0 with no results. Gaming
activity stays unknown.
No match in a populated file exits 2.
The portal redirects each download to its file store under the same resource ID and
file name. Any other destination exits 6.

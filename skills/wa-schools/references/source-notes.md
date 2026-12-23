# Source notes

- Primary owner: Western Australian Department of Education
- Primary source: https://catalogue.data.wa.gov.au/dataset/western-australian-schools-lists
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: apps.det.wa.edu.au, catalogue.data.wa.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The catalogue links to SchoolsListExcel0880.xlsx. Its host returned HTTP 403
for robots.txt but served the public XLSX without authentication. The CLI
downloads the single sheet once and checks its headers, row sequence,
footer, unique codes and published total column before returning matches.

Cell A18 holds the Excel report date in the 1900 system. A20 identifies the
student census year and semester. A report more than 31 days old is rejected
as a precaution. The report date does not date each school's details.
The CLI reads the physical address and the published BN total directly,
leaving postal addresses and individual year counts out.

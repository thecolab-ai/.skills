# Source notes

- Primary owner: Victorian Department of Education
- Primary source: https://discover.data.vic.gov.au/dataset/school-locations-2026
- Data licence: Creative Commons Attribution 4.0 International
- Declared outbound hosts: discover.data.vic.gov.au, content.vic.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use DataVic CKAN package_search for the title phrase School Locations.
Of the annual school-locations-YYYY packages, take the highest year. Require
complete search results, Department publisher, CC BY 4.0 licence, release date,
calendar year coverage and a unique CSV resource on content.vic.gov.au.
The release date comes from release_date, not the catalogue edit time.
The 2026 CSV is Windows-1252. Check the entire download against the published
byte count. A change of publisher, licence, layout or host needs review.

The fixture selects four school records from the Department's 2026 CSV.
The offline contract test re-encodes them to exercise the parser. The smoke
test also reads a live edition. CLI exits 4 on access restrictions, 5 on
network errors and 6 on incomplete or inconsistent data.

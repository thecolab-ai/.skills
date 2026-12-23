# Source notes

- Primary owner: City of Ballarat
- Primary source: https://data.ballarat.vic.gov.au/explore/dataset/annual-animal-registrations-by-suburb/
- Data licence: CC BY 3.0 Australia
- Declared outbound hosts: data.ballarat.vic.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [dataset metadata](https://data.ballarat.vic.gov.au/api/explore/v2.1/catalog/datasets/annual-animal-registrations-by-suburb)
lists annual counts without a fixed refresh schedule. The CLI flags the
newest listed year as potentially incomplete and warns if the register
ends before the previous local year. Earlier years have no completeness
guarantee. The [portal terms](https://data.ballarat.vic.gov.au/terms/terms-and-conditions/)
page says domain terms have not been defined.

The full unpaged JSON export must match the metadata count. The parser
excludes damaged rows and duplicate suburb, animal and year combinations.
It never adds repeated counts. The fixture selects five council records
under the same licence.

Exit 2 indicates invalid input or no match, 3 missing time zone data,
4 blocked or rate limited, 5 network failure and 6 changed or incomplete
source data.

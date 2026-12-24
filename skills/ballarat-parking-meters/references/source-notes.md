# Source notes

- Primary owner: City of Ballarat
- Primary source: https://data.ballarat.vic.gov.au/explore/dataset/realtime1/
- Data licence: CC BY 3.0 Australia
- Declared outbound hosts: data.ballarat.vic.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [dataset metadata](https://data.ballarat.vic.gov.au/api/explore/v2.1/catalog/datasets/realtime1)
says the inventory is typically updated monthly. Snapshots over 62 days
old are flagged as a local safeguard. The portal dataset ID realtime1
does not indicate live parking information. The
[portal terms page](https://data.ballarat.vic.gov.au/terms/terms-and-conditions/)
says domain terms have not been defined.

The full unpaged JSON export must match the metadata count. Each row
needs a name, ID and matching location fields in the Ballarat region.
The fixture selects two council records under the same licence.

Exit 2 indicates invalid input or no match, 4 blocked or rate limited,
5 network failure and 6 changed or incomplete source data.

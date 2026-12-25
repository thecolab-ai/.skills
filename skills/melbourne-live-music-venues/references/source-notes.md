# Source notes

- Primary owner: City of Melbourne
- Primary source: https://data.melbourne.vic.gov.au/explore/dataset/live-music-venues/
- Data licence: CC BY 4.0
- Declared outbound hosts: data.melbourne.vic.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [dataset metadata](https://data.melbourne.vic.gov.au/api/explore/v2.1/catalog/datasets/live-music-venues)
describes the directory as useful with caveats and gives a two-year update
cycle. The modification timestamp is for the dataset. Individual venue
verification dates are unknown. Snapshots over 731 days old are flagged.
The [portal terms](https://data.melbourne.vic.gov.au/terms/terms-and-conditions/)
page says domain terms have not been defined.

The full unpaged JSON export must match the metadata count. Rows need a
name and address, consistent point and latitude/longitude columns in the
Melbourne region, and HTTP(S) links when present. The CLI never opens
venue websites. The fixture trims two City of Melbourne records under
the same licence. Smoke testing reads the live export.

An empty directory exits 0 with empty results. Exit 2 indicates invalid
input or no match in a fully read directory, 4 blocked or rate limited,
5 network failure and 6 changed or incomplete source data, or no match
when some records could not be read.

City of Melbourne robots.txt disallows /api/ including these requests. Check permission before use.

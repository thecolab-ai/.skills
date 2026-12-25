# Source notes

- Primary owner: City of Melbourne
- Primary source: https://data.melbourne.vic.gov.au/explore/dataset/building-permits/
- Data licence: CC BY 4.0
- Declared outbound hosts: data.melbourne.vic.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The City's [dataset metadata](https://data.melbourne.vic.gov.au/api/explore/v2.1/catalog/datasets/building-permits)
documents field types and CC BY 4.0. The CLI reads its processing timestamp
and requests one filtered page from the corresponding Explore v2.1 records
endpoint. New processing does not imply new issue dates. Seven days is a
local warning threshold, with no guaranteed publication interval.

The fixture selects all four entries for a public market loading dock
from the City of Melbourne register. Its repeated numbers and costs are
intentional. The contract test uses the fixture offline. The smoke test
also fetches three live entries. Run the scripts in this skill's scripts
directory. A refusal or rate limit exits 4, connection failures 5 and
incomplete or inconsistent pages 6. Invalid filters exit 2. A verified search with no matching entries succeeds.

City of Melbourne robots.txt disallows /api/ including these requests. Check permission before use.

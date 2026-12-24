# Waste collection areas

- Source: https://data.casey.vic.gov.au/explore/dataset/waste-collection-area/
- Authentication: none
- Last verified: 2026-12-23

Read metadata and one Explore API 2.1 page of polygon attributes via
data.casey.vic.gov.au. A point uses intersects against geo_shape. No
nearest match. The portal listed 128 areas at verification. The largest
suburb had 17. Require total_count to match all returned rows, failing
if over the 100-row page cap. Ward names can repeat across polygons.
Keep distinct ward labels and count all polygons for each zone.
Require a consistent published schedule within each group.

latest_data is data_processed. A client check rejects future timestamps
and warns on layers processed more than 60 days ago. The fixture trims the City
of Casey metadata and four Berwick records (CC BY 3, total adjusted).
Run scripts/test_contract.py offline and scripts/smoke_test.py for a
live check. Bad input exits 2, access refusals 4, network
failures 5 and changed responses 6. A verified search that lists no
area exits 0 with empty results and says the service is unknown.

Robots.txt excludes /api/ from crawling, including this endpoint. Check that your use is allowed.

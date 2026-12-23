# Local road map source

- Authentication: none
- Last verified: 2026-12-23
- Source: https://services1.arcgis.com/ysqWABlYAPsirBVh/arcgis/rest/services/RAMMWFS_LocalRoadClosures_NCCTDC_public_view/FeatureServer/0

[Nelson's notices page](https://www.nelson.govt.nz/1your-council/2alerts-and-notices)
links to the [shared network map](https://tdc.maps.arcgis.com/apps/instant/basic/index.html?appid=727c983d6f3148cbbd79118345032180). Its local layer describes hourly updates
from RAMM. The map popup says 15 minutes. This CLI rejects any selected
feed response with a row refresh over 90 minutes old or in the future.
The layer's Date field uses NZ day/month/year. The output shows that date
in ISO format and compares it with today's date in Pacific/Auckland.
`latest_data` is the latest UpdatedDate_UTC among returned notices.

One count and one bounded GeoJSON query must agree before the road filter
runs. More than 500 segments, repeated object IDs, missing fields, a transfer
limit flag or an empty whole layer give a source error (6). A box or road
with no match gives input error 2. Blocked requests return 4 and network
outages 5. `scripts/provenance.py` provides JSON metadata and error format.

Run `python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
for one live lookup. The trimmed source fixture uses example road names,
replacement descriptions and simplified geometry.

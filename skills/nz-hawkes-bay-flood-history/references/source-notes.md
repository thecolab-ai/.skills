# Source notes

- Primary owner: Hawke's Bay Regional Council
- Primary source: https://services1.arcgis.com/hWByVnSkh6ElzHkf/arcgis/rest/services/Flood_Extent_Observations_gdb/FeatureServer/0
- Data licence: CC BY 4.0. Hastings District Council, Wairoa District Council, Central Hawke's Bay District Council, Napier City Council, Hawke's Bay Regional Council
- Declared outbound hosts: services1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

Item: https://www.arcgis.com/home/item.html?id=674a0badb22848c7a1af09159d8bcd26. Its licence field
reads "CC BY INT 4.0". Updates are "Ad hoc".

- The layer keeps edit history. Every query asks for `Status = 'Current'`, as the publisher says to.
- On 30 December 2026 it held 427 polygons, all current, one event (`NIWE Feb 2023`, version 17) and
  one observation method.
- Before an empty answer is given, the skill counts the current polygons. None at all is a change in
  the source, not a dry result.
- An empty answer needs a point in the Hawke's Bay region: the Stats NZ 2025 boundary, simplified to about
  2 km, with 3 km of slack. Gisborne, Dannevirke and Taupō are therefore errors. A mapped shape always
  counts, wherever it is.
- `--within` uses the service's own distance search. Areas are not reported because the layer's area
  figures are in web map units.
- The fixture holds real records without their shapes.

## Errors and output

Exit 2 is a bad argument, 4 blocked or rate limited, 5 source unavailable, 6 changed source.
With `--json` an error is one object with `error.code`, `error.type` and `error.message`, and
`error.retry_after` when the service names a wait. `scripts/arcgis.py` holds the layer reader,
`scripts/provenance.py` the envelopes, `scripts/fake_arcgis.py` the offline stand-in for tests.

The service's `robots.txt` answered HTTP 403 "Invalid URL" and the queries answered without a key.
[Esri's terms](https://www.esri.com/en-us/legal/terms/web-site-service) bar systematic harvesting,
so keep to the lookups a person asked for.

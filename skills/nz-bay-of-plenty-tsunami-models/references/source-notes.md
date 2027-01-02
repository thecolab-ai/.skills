# Source notes

- Primary owner: Bay of Plenty Regional Council
- Primary source: https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/NaturalHazard_TsunamiInundation_MaxDepth_2500ARI_2025/FeatureServer/0
- Data licence: CC BY-ND 4.0, Bay of Plenty Regional Council
- Declared outbound hosts: services1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

| Scenario | Item | Shapes | Colour word |
|---|---|---|---|
| 2 m wave | https://www.arcgis.com/home/item.html?id=eb8cc28ec47e4ee7a2b67938127a1da3 | 263 | Red |
| 5 m wave | https://www.arcgis.com/home/item.html?id=1a3eeabcb74a439ba9b01a2655b7a97b | 7 | Orange |
| 2,500-year | https://www.arcgis.com/home/item.html?id=02206a4b5db742959d174bee857cf1ad | 10 | Yellow |

- The items describe them as the extent for a 2 m wave height, a 5 m wave height and a 2,500 year average
  recurrence interval. The council made the shapes from GNS Science grids. The steps in the edges are 10 m.
- The only attribute is `Zone`. Each map holds one colour throughout and is drawn in one colour.
- The licence text reads "Creative Commons Attribution 4.0 (CC BY-ND)" and "in unadapted form only".
- Study: Roger JHM, Gusman AR, Hughes L, Wang X, Lukovic B, Power W, Mueller C, Burbidge D 2024.
  Comprehensive Tsunami Inundation Modelling and Evacuation Zone Mapping - GNS Science: Final Report.
  GNS Science Consultancy Report 2024/139.
- The three maps reach from 175.898 to 178.144 east and 37.164 to 38.084 south. Points outside that, or
  outside the Bay of Plenty region, are answered with `inside: null` unless a map does show something there.
  The region is the Stats NZ 2025 boundary simplified to about 2 km, with 3 km of slack. Inland places in
  the region may not have been modelled, and the source does not say.
- Shapes are never downloaded. The service tests the point.

## Errors and output

Exit 2 is a bad argument, 4 blocked or rate limited, 5 source unavailable, 6 changed source.
With `--json` an error is one object with `error.code`, `error.type` and `error.message`, and
`error.retry_after` when the service names a wait. `scripts/arcgis.py` holds the layer reader,
`scripts/provenance.py` the envelopes, `scripts/fake_arcgis.py` the offline stand-in for tests.

The service's `robots.txt` answered HTTP 403 "Invalid URL" and the queries answered without a key.
[Esri's terms](https://www.esri.com/en-us/legal/terms/web-site-service) bar systematic harvesting,
so keep to the lookups a person asked for.

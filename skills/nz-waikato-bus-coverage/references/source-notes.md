# Source notes

- Publisher: Waikato Regional Council
- Primary source: https://services.arcgis.com/2bzQ0Ix3iO7MItUa/arcgis/rest/services/WDP_BUS_STOP/FeatureServer/0
- Hosts: `services.arcgis.com` is read. `www.arcgis.com` is only linked, for the item pages and terms.
- Authentication: none
- Last verified: 2026-12-30

| Layer (all `FeatureServer/0`) | Records on 2026-12-30 |
|---|---|
| `WDP_BUS_STOP` | 2,511 stop and route pairs, 1,560 stops, 39 routes |
| `WDP_BUS_ROUTE_TRIPS_HAMILTON` | 88 route variants, 21 routes |
| `WDP_BUS_ROUTE_TRIPS_REGIONAL` | 74 route variants, 18 routes |

The stop layer repeats a stop for every route that serves it. The line layers hold one line per `SHAPE_ID`, with the destination
sign and `LAST_UPDATED`. All 162 lines were dated 2026-12-23. All records parsed.

Each run checks the item id and fields of all three layers, asks for a count, then pages by `OBJECTID` until the count is met. A
zero count proves an empty answer. If any of the three layers fails, the whole command fails, because half the network would
read as "no bus". `--near` uses the service's own distance filter in metres. Stops are checked again locally.

242 stop names have macrons published as UTF-8 read as Windows-1252, such as `PÅ` plus an invisible character for `Pō`. All 242 repair cleanly.

Exit codes: 0 answered (also when an area is empty), 2 bad request, or unknown stop or route, 4 blocked or limited, 5 unavailable, 6 changed or
inconsistent source. The service host answers its robots.txt with HTTP 403, so there are no crawler rules to read.

# GeoNet API notes

Public base:

```text
https://api.geonet.org.nz/
```

Verified endpoints:

- `quake?MMI=<n>` returns GeoJSON FeatureCollection of recent earthquakes filtered by reported/intensity MMI.
- `quake/<publicID>` returns detail GeoJSON FeatureCollection for one event. An unknown but well-formed ID returns an empty feature list with HTTP 200, which the CLI reports as an error (exit 5).
- Both quake endpoints carry `quality`: `best`, `preliminary`, `automatic` or `deleted`. `deleted` means withdrawn; on 22 December 2026 that was 21 of 100 events at MMI 3. The CLI stops with exit 6 on any other value, because it could no longer tell which events are withdrawn.
- `intensity?type=reported&publicID=<publicID>` returns felt reports in a time window around the quake: `count`, `count_mmi` and one point per area. Each point's `mmi` is the strongest report there (GeoNet's default `aggregation=max`).
- `volcano/val` returns GeoJSON FeatureCollection of volcanic alert levels.
- `news/geonet` returns recent GeoNet news and volcanic activity bulletins.

Boundary: public read-only geohazard data. The CLI is not an emergency alerting system; always refer users to official Civil Defence/GeoNet guidance for safety-critical decisions.

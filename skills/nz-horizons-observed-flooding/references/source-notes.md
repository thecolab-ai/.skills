# Source notes

- Primary owner: Horizons Regional Council
- Primary source: https://services1.arcgis.com/VuN78wcRdq1Oj69W/ArcGIS/rest/services/NaturalHazards_ObservedFloodingExtent/FeatureServer
- Data licence: CC BY 4.0, Horizons Regional Council
- Declared outbound hosts: services1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

Item: https://www.arcgis.com/home/item.html?id=e98fcfef8c0843d8ac567bc6b39ea8ff. Licence field:
"Creative Commons 4.0", linked to Attribution 4.0.

- `/layers` describes all twenty layers in one call, and `/query` with `layerDefs` searches ten
  at a time. More than that makes an address the server rejects with HTTP 404.
- Layers are matched by name, not number. A new layer whose name says "Observed Flooding Extent" is
  searched. A layer that is missing, renamed, or without its expected notes is named in a warning and
  makes the answer partial.
- "1990/2004 Observed Flooding Extent - Whanganui" holds four events (March 1990, July 1998, October
  1998, February 2004), so its dates come from the `Event` label.
- "20001000" has day 00 and is given as 2000-10. The SH57a layer's `eventdat` is 30 December 1899 in
  every row, a blank from an old database, so only its name is used.
- That search across layers accepts a `distance` and silently ignores it, so `--within` asks each layer
  in turn (about twenty small requests).
- On 30 December 2026 seven of the eight breach points were inside the February 2004 outline and the
  eighth was within 300 m of it.
- Left out: the `REASON`, `EDITOR` and `Comment` fields, which name people, and photo file names, which
  hold addresses.
- An empty answer needs a point in the Manawatū-Whanganui region: the Stats NZ 2025 boundary, simplified to
  about 2 km, with 3 km of slack. A mapped shape always counts, wherever it is.

## Errors and output

Exit 2 is a bad argument, 4 blocked or rate limited, 5 source unavailable, 6 changed source.
With `--json` an error is one object with `error.code`, `error.type` and `error.message`, and
`error.retry_after` when the service names a wait. `scripts/arcgis.py` holds the layer reader,
`scripts/provenance.py` the envelopes, `scripts/fake_arcgis.py` the offline stand-in for tests.

The service's `robots.txt` answered HTTP 403 "Invalid URL" and the queries answered without a key.
[Esri's terms](https://www.esri.com/en-us/legal/terms/web-site-service) bar systematic harvesting,
so keep to the lookups a person asked for.

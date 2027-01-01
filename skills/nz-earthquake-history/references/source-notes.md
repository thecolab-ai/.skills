# Source notes

- Primary owner: GeoNet
- Primary source: https://wfs.geonet.org.nz/
- Data licence: CC BY 3.0 New Zealand
- Declared outbound hosts: wfs.geonet.org.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use the documented quake_search_v1 GetFeature query with explicit UTC
bounds, including the first midnight and excluding midnight after the
last day. Daylight saving can make a local day 23 or 25 hours. Local
dates describe mainland NZ even for offshore events. This does not
reconstruct historical civil time at each epicentre.

The service returns a GeoJSON collection without an independent count.
On 26 December 2026 the 14 November 2016 NZ day with a minimum magnitude
of 10 returned the complete two-field collection in `tests/fixtures/empty.json`.
The same day at magnitude 6 returned six earthquakes. Check the final WFS
path and all decoded query parameters before interpreting the collection.
Request 501 rows to detect overflow before excluding other event types.
Check each earthquake's origin, magnitude and coordinates against the
request. The service also returns blasts, unlocatable events and other
types. Select earthquake labels locally because an upstream event type
predicate can silently lose records. Exclude deleted or rejected entries.
Translate the documented -9 sentinel for depth and magnitude to null.

`latest_data` is the latest returned origin in UTC, when available.
`modified_utc` is GeoNet's event modification timestamp. Neither dates
the catalogue as a whole. The trimmed fixture uses four unmodified
features from the 22 February 2011 NZ day, minimum magnitude 4.

GeoNet’s robots.txt excludes the WFS query path /geonet/ows from crawling.

# Source notes

- Primary owner: Geoscience Australia
- Primary source: https://earthquakes.ga.gov.au/geoserver/earthquakes/wfs
- Data licence: CC BY 4.0 for covered GA material
- Declared outbound hosts: earthquakes.ga.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [WFS capabilities](https://earthquakes.ga.gov.au/geoserver/earthquakes/wfs?service=WFS&request=GetCapabilities)
advertise earthquakes:earthquakes_seven_days_rounded_magnitudes. The fixed
GetFeature request applies located_in_australia='Y' on the server. It checks
the returned, matched and total counts against the feature array. It refuses
an empty feed, another page or more than 250 matches. `paging_complete`
only covers this query. The two-event sample omits unused columns and
adjusts the counters to match.

The reader checks EPSG:4326 points against longitude and latitude fields.
Depth uncertainty, when given, is in km. JSON keeps source depth precision.
Age checks use the WFS response timestamp, allowing 30 minutes of caching
and two minutes of clock skew. Origins must fall in the preceding seven
days with five minutes of tolerance at the older boundary. Never use the
epicentral local clock field as UTC.

JSON returns `meta` and `results`. GeoJSON returns `meta` and `features`.
Exit 2 means invalid input, 4 blocked or rate limited, 5 unavailable and 6
stale, malformed or incomplete data.

---
name: nsw-fire-stations
description: "New South Wales Fire and Rescue station directory. Find FRNSW station numbers, addresses, map points, zone and roster category by name, number, postcode or map box. Dated snapshot only. Excludes Rural Fire Service, live staffing and dispatch."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Fire and Rescue NSW"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.fire.nsw.gov.au/feeds/stations-georss.php"
  thecolab.allowed_domains: "www.fire.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Fire and Rescue NSW stations

Look up published locations and station details for FRNSW. Rural Fire
Service brigades are outside this directory. This is a dated snapshot.
Never infer current staffing, dispatch coverage, access or availability.

```bash
python3 scripts/cli.py --name Aberdeen
python3 scripts/cli.py --number 202 --json
python3 scripts/cli.py --postcode 2000 --bbox 151.2,-33.88,151.22,-33.87 --format geojson
```

- Supply one or more filters. All must match. A station name fragment ignores
  case, accents, quotes and periods after St or Mt. A dash matches a space.
  Numbers are padded to three digits. Postcodes use four digits from the address.
  A complete directory with no match exits 2.
- Report `partial`, `skipped_count` and the names in `skipped`. These cover
  the whole feed before filtering. If damaged stations prevent verification
  and there is no readable match, the command exits 6.
- Use WGS84 decimal degrees west,south,east,north. GeoJSON returns station
  points as longitude, latitude. The feed total counts stations before filtering.
- Report the [GeoRSS](https://www.fire.nsw.gov.au/feeds/stations-georss.php) publication time
  for addresses and points, including its original offset. The observed +12:00
  differs from Sydney time. The [Station Index](https://www.fire.nsw.gov.au/contact/contact-details/locations/station-index)
  gives numbers, names, zones and roster categories without an update date.
  Include both sources and UTC retrieval time. Records can be outdated even
  when both directories agree. [Checks and limits](references/source-notes.md).

[Copyright](https://www.fire.nsw.gov.au/website-documents/copyright) and
[terms](https://www.fire.nsw.gov.au/website-documents/terms-and-conditions)
apply. Acknowledge Fire and Rescue NSW. Crown copyright permits personal,
in-house or non-commercial reproduction with attribution. Seek formal
permission for other uses. Trademarks require express permission.

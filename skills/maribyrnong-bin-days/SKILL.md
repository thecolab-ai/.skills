---
name: maribyrnong-bin-days
description: "Check Maribyrnong bin collection days in Melbourne, Victoria, Australia by map coordinates or council collection zone. Read default collection frequencies, garbage weekdays, recycling colour and green waste week labels. Does not resolve addresses, calculate dates or check holiday changes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "maribyrnong"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "City of Maribyrnong"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://services2.arcgis.com/PovBcp8J7VQYyDEI/arcgis/rest/services/WASTE_COLLECTIONZONE_PLY/FeatureServer/0"
  thecolab.allowed_domains: "services2.arcgis.com,www.maribyrnong.vic.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Maribyrnong bin days

Use this for the City of Maribyrnong in Melbourne’s inner west.
Run from the skill folder.

```bash
python3 scripts/cli.py --point 144.9,-37.8
python3 scripts/cli.py --zone 4 --json
```

- Give either a WGS84 map point in decimal degrees, longitude first,
  or a collection zone reference from 1 to 10 such as `4` or `"Zone 04"`.
  The selected point or zone goes to the council’s ArcGIS service. No address lookup.
- Report all matching zones together. Multiple intersections mean the
  point is ambiguous. Even a single match is an indicative default for
  registered properties. It cannot confirm service at a particular address.
  Report `meta.skipped_count` and the names in `meta.skipped` for any unreadable
  schedules. A boundary match remains ambiguous if only one row is readable.
- Keep the recycling colour and green waste week with their weekdays.
  Report the three `*_frequency_days` intervals where available. Neither
  labels nor frequencies establish a collection date. Local weekdays use
  Australia/Melbourne including daylight saving. Timestamps are UTC.
- Link the [council calendar](https://www.maribyrnong.vic.gov.au/Residents/Bins-and-recycling/Bin-Calendars).
  Holidays and disruptions can affect collections. The calendar is a
  reference link and is not fetched by the command.

Credit City of Maribyrnong’s [Bin Collection Zones](https://www.arcgis.com/home/item.html?id=8c5f85c108a84aa7b61989e379780e98).
The terms describe general information only and disclaim liability for
errors, omissions and reliance including missed collections. No open
licence is stated. Check permission before reuse. See
`references/source-notes.md` for completeness and dates.

ArcGIS refused robots.txt with HTTP 403, so its crawler rules could not be verified.

A verified map query with no records exits 0 on the first page. Map coverage remains unknown.

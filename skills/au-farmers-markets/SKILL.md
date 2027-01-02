---
name: au-farmers-markets
description: "Find Australian farmers’ markets near coordinates in the Australian Farmers’ Markets Association directory. Look up addresses, recurring market days and listed local hours, including conflicting listings. No confirmed event dates or cancellation notices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Australian Farmers’ Markets Association"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://farmersmarkets.org.au/find-a-market/"
  thecolab.allowed_domains: "farmersmarkets.org.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian farmers’ market directory

Use Python 3.10+ and the repository's lib/nzfetch.py. This site timed out
from a cloud server and worked from a home connection. No key required.
Use a public point such as a suburb centre. The coordinates are sent to
the association in a GET request.

```bash
python3 skills/au-farmers-markets/scripts/cli.py near -33.8688 151.2093 --json
python3 skills/au-farmers-markets/scripts/cli.py near -33.8688 151.2093 --find Casula
python3 skills/au-farmers-markets/scripts/cli.py near -37.8136 144.9631 --bbox 144.99,-37.82,145.04,-37.75 --format geojson
```

- Give **latitude then longitude** in WGS84. The upstream radius `--km`
  accepts 10, 25, 50 (default), 100, 200, 500, 1000 or 4000 kilometres.
  `--find` filters locally by a substring of the market name, either address
  line, city, state or postcode. It ignores case, accents and quotes and
  treats dashes as spaces. The optional local
  `--bbox minLon,minLat,maxLon,maxLat` keeps points inside or on the box.
  GeoJSON uses longitude, latitude. Directory pins can disagree with street
  addresses. Neither is independently verified.
- Report `market_days` verbatim alongside the weekday hours in market local
  time. Preserve monthly and seasonal qualifications. The published times
  follow local clocks, including daylight saving where applicable.
  Check `schedule_warning`. If weekdays conflict, report both as conflicting
  source fields and leave the actual schedule unknown. Keep separate IDs
  when same-name listings in one locality give different hours. Nulls mean unknown.
- This is an association directory, with no assurance of current operation
  or event dates. Include the source URL and UTC retrieval time. There is
  no per-market update date (`data_date` null). Do not infer freshness.
- `total` is the count before local filtering. The service has no next page.
  At 200 results, `partial` is true and `total` is null. `returned` counts
  output rows. Malformed listings also set `partial`. Report `skipped` and
  `skipped_records` when present. A verified empty radius exits 0. A local
  miss on a complete populated search or invalid input exits 2. A miss
  on a partial listing exits 6. Blocks, network errors and schema failures
  exit 4, 5 and 6.

The [directory](https://farmersmarkets.org.au/find-a-market/) states
© Australian Farmers’ Markets Association. No open licence or commercial
permission was identified. See [source notes](references/source-notes.md).
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one
live search.

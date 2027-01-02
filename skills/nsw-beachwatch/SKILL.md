---
name: nsw-beachwatch
description: "Look up New South Wales, Australia Beachwatch pollution forecasts and the latest dated water quality sample rating by swimming site name or map area. Covers monitored beaches and waterways in the public feed. No swimming safety verdicts, surf conditions or historical series."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "NSW Beachwatch"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://api.beachwatch.nsw.gov.au/public/sites/geojson"
  thecolab.allowed_domains: "api.beachwatch.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW Beachwatch

Run from the skill folder with Python 3.10+ and Australia/Sydney time zone data.

```bash
python3 scripts/cli.py --site Terrigal
python3 scripts/cli.py --site "Newcastle Beach" --json
python3 scripts/cli.py --bbox=150.85,-34.5,150.96,-34.38 --format geojson
```

- Search site names by case-insensitive substring. Keep separate matches such
  as Terrigal Beach and Terrigal Lagoon distinct. Omit filters for the feed.
  Bounding boxes use inclusive local point containment in WGS84 decimal
  degrees, west longitude, south latitude, east longitude, north latitude.
- Results are alphabetical. Check `total_matches`, `returned` and `truncated`.
  Increase `--limit` (default 20) to see more. A missing site leaves conditions
  unknown. The feed covers only participating sites.
- Report `pollution_forecast` with its timestamp and site. It predicts
  pollution. Never declare a site safe or unsafe. A stale or unavailable
  forecast is null and makes the response partial. Keep `sample_result` and
  the publisher's numeric `sample_rating` with `sample_observed`, even when
  weeks old. Never use a sample as a substitute for today's forecast.
- Timestamps preserve publisher offsets. The forecast day follows Sydney
  local time (AEST or AEDT). Retrieval is UTC. `latest_data_kind` identifies
  whether `latest_data` is the newest current forecast among returned sites
  or, if none, the newest sample observation.
- JSON uses `meta` and `results`. GeoJSON uses `meta` and `features`.
  Errors include `error` and empty `results`. See [source notes](references/source-notes.md)
  for update checks, exit codes, fixtures and tests.

Credit NSW Beachwatch, Department of Planning and Environment. The
[feed conditions](https://beachwatch.nsw.gov.au/waterMonitoring/beachwatchDataFeeds)
state Crown copyright unless otherwise credited and CC BY 4.0 subject to
exemptions. The skill filters, reformats and flags older records. The
publisher gives no guarantee of forecast accuracy.

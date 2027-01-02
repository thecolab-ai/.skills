---
name: brisbane-clearways
description: "Find mapped parking clearways and their published operating hours in a Brisbane, Queensland bounding box. Excludes loading zones, temporary restrictions and live parking availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "transport"
  thecolab.source_owner: "Brisbane City Council"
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/explore/dataset/parking-clearways/information/"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane Clearways

Find council clearway lines touching or crossing a map area in Brisbane, Australia.
Run from this skill directory. Supply west,south,east,north in WGS84 decimal
degrees. The CLI filters the full export locally and returns whole lines.

```bash
python3 scripts/cli.py --bbox 153.038,-27.4472,153.039,-27.444
python3 scripts/cli.py --bbox 152.9,-27.6,153.1,-27.4 --json
python3 scripts/cli.py --bbox 152.968,-27.499,152.971,-27.497 --format geojson
```

JSON returns object IDs, `operational_time`, `shape_length` and geometry.
GeoJSON returns a FeatureCollection. Length is the council value for the
whole line. The portal gives no unit. Both formats include source processing
time, coverage end and update due dates when published, retrieval time (UTC),
totals, skipped rows and unknown hours IDs.
Quote hours verbatim in Brisbane local time (AEST, UTC+10 year round).
Some labels appear abbreviated or contradictory. Never infer all-day hours
from missing text, or whether someone can park or stop. No match only means
no readable mapped line intersects the box. Report partial results explicitly.

[Parking — Clearways](https://data.brisbane.qld.gov.au/explore/dataset/parking-clearways/information/)
© Brisbane City Council 2026, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the council and identify filtering or format changes when reusing.
[robots.txt](https://data.brisbane.qld.gov.au/robots.txt) disallows access to /api/.
robots.txt disallows automated access to this path; check that your use is allowed.

See [source notes](references/source-notes.md) for export checks, the 30-day freshness warning and error codes.

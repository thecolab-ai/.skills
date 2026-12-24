---
name: vic-jemena-outages
description: "Look up Victoria, Australia electricity outages shown by Jemena in Melbourne by suburb or postcode. Returns current listings and recently restored groups, counts and restoration times. Excludes single-customer outages, cancelled jobs, gas and address checks. Australian network access may be required."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "public-data"
  thecolab.source_owner: "Jemena"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://poweroutages.jemena.com.au/data/all-outages.json"
  thecolab.allowed_domains: "poweroutages.jemena.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Jemena electricity outages in Melbourne

Read the [Jemena power outage map](https://poweroutages.jemena.com.au/)
using Python 3 and the system Australia/Melbourne time zone database.
Overseas networks can receive HTTP 403. Use an Australian connection
if blocked. Run from this skill folder.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --json
```

Add `--area` followed by an exact suburb name (case insensitive) or
four-digit postcode. The default returns all matching map groups.

- Report each group separately with its listed suburbs and customer count.
  Restored groups can appear alongside a continuing interruption in the
  same suburbs. Counts can overlap. Do not sum or infer individual supply.
- Quote each event update (`event_updated_at`) and retrieval time in UTC.
  `meta.latest_data` is the newest verified visible event update across
  the map. Report any partial flag and skipped event or group positions.
  Updates without offsets are interpreted as Melbourne local time. Each
  event must be no more than 20 minutes old by its update timestamp.
  The event times have no source offset. Interpret them as Melbourne
  local time with daylight saving. Distinguish reported restoration from
  estimates. When `estimate_source` is `PlannedEndTime`, quote the time
  as a planned end. A past estimate alone cannot establish restoration.
- Single-customer and cancelled outages, entries without a map location
  and restorations over 24 hours old are excluded. No matches leaves
  coverage unknown. [Source details](references/source-notes.md).

[Jemena's terms of use](https://www.jemena.com.au/about-us/terms-of-use/)
allow personal non-commercial access and download only, with content
and copyright notices unchanged. Other uses require written consent.
© Jemena. Retain the source values and attribution. Do not republish the
map or data. The fixture uses the field layout with synthetic values.

The outage host returned HTTP 403 for robots.txt, so crawl rules are unknown.

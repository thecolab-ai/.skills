---
name: qld-translink-service-updates
description: "Search Queensland, Australia Translink service notices for bus, train, ferry and tram disruptions, closures and planned changes by station, route or other text. Returns published RSS summaries and dates. Coverage is partial and cannot confirm live operations or departures."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "transport"
  thecolab.source_owner: "Translink, State of Queensland"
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
  thecolab.source_url: "https://translink.com.au/service-updates/rss"
  thecolab.allowed_domains: "translink.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland Translink service updates

Use Python 3.10+ and the shared repository library. Run from this skill directory.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --text Moorooka
```

Search a whole word or phrase in titles and listed services with `--text` (case
insensitive). A number can match a stop as well as a route. Omit the filter
to read all published summaries in source order. No match returns code 2.
Cite the notice URL and retrieval time. Feed freshness is unknown.

**Report partial coverage every time.** This is a notice search. The feed can
lag by hours, omit routes or list expired notices as Current. A missing match
cannot establish normal service. Keep the published category separate from
actual operating conditions. Preserve ellipses and quote the source dates as
day/month/year in Queensland AEST (UTC+10 all year). Some end times have no
explicit date. Never infer a missing end date or ongoing closure.

[Website copyright](https://translink.com.au/legal/copyright) allows unaltered
State of Queensland material for personal non-commercial or internal
organisational use. Other reproduction or commercial use requires written
permission subject to the Copyright Act 1968. No open-data licence assumed.

See [source notes](references/source-notes.md) for field meanings and checks.

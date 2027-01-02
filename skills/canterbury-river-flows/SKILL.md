---
name: canterbury-river-flows
description: "Read provisional New Zealand river and lake gauge observations from Environment Canterbury by site, river or region. Use for latest reported stage, flow, hourly change and seven-day peaks. Excludes ESNZ and NIWA gauges, forecasts, flood advice and irrigation restrictions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Environment Canterbury"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.ecan.govt.nz/data/riverflow"
  thecolab.allowed_domains: "www.ecan.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canterbury river and lake gauges

Use for the latest raw observations in Environment Canterbury’s two
[river flow tables](https://www.ecan.govt.nz/data/riverflow). They can be
revised. The [copyright terms](https://www.ecan.govt.nz/info/copyright)
allow personal, informational and non-commercial use only. Other use
requires written permission from the council.

From the repository root, search both tables by part of a name, or select a
region and exact numeric site ID. Name searches ignore accents and apostrophes. Omit the site to return all supported rows.

```bash
python3 skills/canterbury-river-flows/scripts/cli.py --site Waimakariri
python3 skills/canterbury-river-flows/scripts/cli.py --region south --site 69607 --json
```

- Report the full site label, sample time and age alongside stage (m), flow
  (m³/s), change (mm/h) and any seven-day peak. Keep stage-only or high-flow
  qualifiers. Treat mean annual and 1 in 10 year flood figures as site
  reference flows in m³/s. A blank is unknown. Stage is a gauge reading, not water depth.
- The council uses NZ standard time (UTC+12) even in summer. Preserve the
  source stamp. The year and age are inferred. Flag stale or future stamps
  explicitly and avoid presenting those values as current.
- When `meta.partial` is true, report the count and names in `meta.omitted`.
  Keep valid observations when a flood reference is unreadable. Report the
  affected sites and fields from `meta.warning`.
  Name any regions in `meta.empty_regions` and state that their coverage is unknown.
  Invalid observations are omitted across the requested regions, even if
  outside the local filter. A lookup with no usable match fails.
- The tables include partner sites. Rows labelled ESNZ or NIWA are excluded.
  No forecasts, safety assessments or water take rules.
- Read [source notes](references/source-notes.md) for time and coverage limits.
  JSON uses `scripts/provenance.py`. Run `scripts/test_contract.py` offline and
  `scripts/smoke_test.py` for one live northern table.

Environment Canterbury robots.txt excludes /search, which this lookup avoids.

The CLI reads the river lists and avoids the RiverflowData path excluded in robots.txt.

Report omitted gauges by name and count, including missing identifiers, duplicate IDs and malformed readings.

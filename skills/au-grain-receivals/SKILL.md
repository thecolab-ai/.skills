---
name: au-grain-receivals
description: "Read the latest Australian GrainCorp harvest report for tonnes received since the last update and season totals in Queensland, NSW, Victoria and across its up-country sites. No grain prices, production forecasts or direct-to-port volumes."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,vic,qld"
  thecolab.category: "farming"
  thecolab.source_owner: "GrainCorp"
  thecolab.source_type: "commercial"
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
  thecolab.source_url: "https://www.graincorp.com.au/category/harvest-updates/"
  thecolab.allowed_domains: "www.graincorp.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# GrainCorp harvest receivals

Use the latest [GrainCorp harvest update](https://www.graincorp.com.au/category/harvest-updates/)
to see how much grain growers delivered to its up-country sites.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --json
```

- Give tonnes since the previous report and cumulative season tonnes for
  Queensland, New South Wales, Victoria and the published network total.
  The total already includes the states. Reporting intervals can vary.
- Include the source exclusions. The total excludes direct-to-port
  receivals and winter crop received before 1 October of the starting year.
  Coverage is limited to this network. No production forecasts or prices.
- Cite the report link, season, as-at date and UTC retrieval time. Flag a
  report over 14 days old as stale, including outside harvest season.
- State the returned and source row counts. If partial, give skipped rows,
  missing regions or inconsistent totals. Preserve published figures.
  Bad arguments exit 2, missing time zone data 3, access or rate limits 4,
  network errors 5 and unverifiable reports 6.

[GrainCorp terms of use](https://www.graincorp.com.au/terms-of-use/) restrict
alteration, reproduction, storage in a retrieval system and transmission
unless authorised in writing or permitted by the Copyright Act 1968 (Cth).
No open licence or commercial reuse grant identified. Check permission
before use. See [source notes](references/source-notes.md).

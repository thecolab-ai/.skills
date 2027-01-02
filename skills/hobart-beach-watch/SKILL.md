---
name: hobart-beach-watch
description: "Find Hobart Beach Watch pollution forecasts, dated weekly water sample results and long-term ratings for swimming sites on the Derwent Estuary in Tasmania, Australia. In season only. No Bay Watch sites or swimming safety verdicts."
license: MIT
compatibility: "Requires Python 3.10+, system timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.place: "hobart"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Derwent Estuary Program"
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
  thecolab.source_url: "https://www.derwentestuary.org.au/beach-watch/"
  thecolab.allowed_domains: "www.derwentestuary.org.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hobart Beach Watch

Read [Derwent Estuary Program Beach Watch](https://www.derwentestuary.org.au/beach-watch/) for swimming sites during December to March. `--site` is a case-insensitive substring. Parentheses are optional and `Nutgrove west` matches `Nutgrove Beach (west)`. Keep separate results for different ends of a beach. Bay Watch environmental sites are excluded.

```bash
python3 skills/hobart-beach-watch/scripts/cli.py --json
python3 skills/hobart-beach-watch/scripts/cli.py --site Kingston
```

Show all three source labels together, including the dates. The daily pollution forecast is a prediction for the displayed day. The weekly sample result can be older than seven days. The long-term grade covers five years. N/A means unavailable. Report null labels as unknown and include the named partial warning. A past Pass gives no assurance of today's conditions. Do not provide a swimming verdict. Include the source link for DEP's separate warnings about heavy rain, stormwater pipes and urban rivulets.

With `--json`, read `results` and `meta` for the URL, publisher, UTC retrieval time, listed and returned site counts and paging flag. Dates are local to Tasmania (Australia/Hobart, AEST or AEDT). `latest_data` is the forecast date. Quote `meta.warning`. If a site cannot be verified against its map entry, report `meta.skipped_count` and `meta.skipped_sites` with the remaining results. Earlier forecasts in the same season cover only their printed dates. Today’s forecast is then unknown. A null sample date means the sample age is unknown. See [source notes](references/source-notes.md).

© Derwent Estuary Program. The [copyright notice and disclaimer](https://www.derwentestuary.org.au/disclaimer/) permit non-commercial downloading, printing and reproduction. Other uses require permission from DEP unless otherwise licensed or allowed by law.

A missing or empty site table exits 6 because no empty publication was verified. A filter miss in a complete listing exits 2. A miss with unverified sites exits 6.

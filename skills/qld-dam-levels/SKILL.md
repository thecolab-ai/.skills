---
name: qld-dam-levels
description: "Look up South East Queensland, Australia dam levels from Seqwater. Use for Wivenhoe, Somerset or other listed dams, percent full, megalitres, observation times and spill comments. Excludes release schedules and flood warnings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Seqwater"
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
  thecolab.source_url: "https://www.seqwater.com.au/dam-levels"
  thecolab.allowed_domains: "www.seqwater.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# South East Queensland dam levels

Run from the skill folder. Omit `--dam` to see every listed name.

```bash
python3 scripts/cli.py levels --json
python3 scripts/cli.py levels --dam Wivenhoe
python3 scripts/cli.py levels --dam "Lake Samsonvale" --json
```

Match an exact name, the part before parentheses or the alternative name
inside them. Case and a trailing “Dam” are optional. An unknown name fails.

Quote each dam's `observed_at` in Queensland AEST (UTC+10 all year).
The page time in `meta.latest_data` can be newer. Readings are automated
and unverified. Label `stale` rows as historical only. The skill flags
observations older than six hours and rejects pages older than six hours.

Volumes are megalitres (ML). Preserve the published percentage even above
100% and include any supply-level notes. A missing comment gives no spill
information. These are storage readings only. Do not infer releases or
flood conditions.

[Seqwater's dam levels page](https://www.seqwater.com.au/dam-levels)
states no reuse licence for this table. Check permission before redistributing.
See [source notes](references/source-notes.md) for coverage and testing.

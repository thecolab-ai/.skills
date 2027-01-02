---
name: vic-public-transport-patronage
description: "Read monthly public transport patronage estimates for Victoria, Australia. Use for Melbourne train, bus and tram boardings, V/Line train and coach, and regional bus totals for a month or published history. Statewide mode counts exclude station detail and live passenger loads."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "transport"
  thecolab.source_owner: "Department of Transport and Planning, Victoria"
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
  thecolab.source_url: "https://opendata.transport.vic.gov.au/dataset/monthly-public-transport-patronage-by-mode"
  thecolab.allowed_domains: "opendata.transport.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# Victorian public transport boardings

Run from the skill folder using Python 3.10+ and system time zone data.
The default is the latest **published** month in Victoria.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --month 2024-11 --json
python3 scripts/cli.py --all --json
```

- Report the calendar month in Australia/Melbourne, mode and estimated
  boardings. A passenger may board multiple services. Counts cover passengers
  aged five and over and exclude train transfers in the same direction.
- Repeat `meta.warnings` and name any `unknown_modes`. A null count means
  missing or malformed source data. Never coerce it to zero. At verification
  the series ended June 2026 despite a stated two-month publication lag.
- The department supplements myki transactions with estimates. Methods
  changed for free travel from late November 2025 and for trams from January
  2026. Preserve those caveats when comparing periods. V/Line figures
  include estimates, special services and coach replacements.
- Credit the [Victorian Department of Transport and Planning](https://opendata.transport.vic.gov.au/dataset/monthly-public-transport-patronage-by-mode).
  The data and trimmed fixture are reformatted under
  [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/).

See [source notes](references/source-notes.md) for coverage checks and tests.

---
name: au-road-deaths
description: "Look up Australian road deaths nationally or by state and territory in the National Road Safety Data Hub monthly report. Compare the latest reported month, year to date or rolling 12 months with a year earlier. Preliminary death counts only, excluding crash counts and population rates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "National Road Safety Data Hub"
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
  thecolab.source_url: "https://datahub.roadsafety.gov.au/reporting/monthly-road-deaths"
  thecolab.allowed_domains: "datahub.roadsafety.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian road deaths

Run from the skill folder with Python 3.10+ and public internet access.

```bash
python3 scripts/cli.py month
python3 scripts/cli.py ytd --state QLD --json
python3 scripts/cli.py rolling --state AU --json
```

- `month` is the latest **reported** month, `ytd` runs from January
  through that month and `rolling` covers the 12 months ending then.
  Quote both period labels. Each previous count covers the equivalent
  period one year earlier, even when the report crosses a year boundary.
- Omit `--state` for all jurisdictions and the national total or select
  NSW, VIC, QLD, SA, WA, TAS, NT, ACT or AU. AU already includes all eight.
  Counts measure people killed. A single crash may cause multiple deaths.
  Recent months are preliminary and subject to revision.
- Every command takes `--json` for `meta` and `results`. Cite the
  [National Road Safety Data Hub monthly report](https://datahub.roadsafety.gov.au/reporting/monthly-road-deaths),
  release date and retrieval date. The reported month is `latest_data`.
  Publication dates are Australian calendar dates. Retrieval is UTC.
  See `references/source-notes.md` for source checks and limits.

© Commonwealth of Australia. The department's
[copyright terms](https://www.infrastructure.gov.au/copyright) permit
information use subject to the Copyright Act 1968. Acknowledge the rights
owner and reference the conditions on reproduction. CC BY 4.0 applies where
marked with the CC logo. No open licence is assumed for these tables.

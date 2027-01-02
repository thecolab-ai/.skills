---
name: au-aps-remuneration
description: "Find Australian Public Service survey pay distributions by Graduate, APS, EL or SES classification. Shows employee counts, median and average base salary, percentiles, benefits, bonuses, allowances and total reward. Excludes individual, agency and contractual pay rates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Australian Public Service Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.apsc.gov.au/remuneration-report"
  thecolab.allowed_domains: "www.apsc.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Public Service remuneration

Read the [Australian Public Service Commission survey](https://www.apsc.gov.au/remuneration-report)
from the skill folder. The default compares base salary distributions across
Graduate, APS 1–6, EL 1–2 and SES 1–3.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --level APS6 --component all --json
python3 scripts/cli.py --level "EL 1" --component "Total Reward" --json
```

- Use an exact classification, ignoring spaces and case. Component searches
  match part of a name, ignoring case. Use `all` for every component.
- Cite the snapshot and publication dates, UTC retrieval time, workbook,
  table, component and classification. Keep any stale warning. Give the
  employee count for that row. Component populations overlap.
- Dollar figures are annualised full-time equivalent AUD, rounded to the
  nearest dollar. P5 and P95 are the 5th and 95th percentiles. Q1 and Q3
  are quartiles. A zero count with blank amounts gives nulls.
- Total remuneration package includes benefits. Total reward adds bonuses.
  The separate TR + Allowances row includes allowances. Do not sum medians.
  This historical survey cannot establish current pay rates, offers,
  entitlements or individual pay. See the [source notes](references/source-notes.md).
- Report the returned and verified row counts. If partial, disclose the
  skipped component rows or tables by name and count. A missing match on
  a partial workbook is inconclusive.

Attribute results as based on the Australian Public Service Commission’s
APS Remuneration Data for the stated snapshot. Include the copyright year,
selection and rounding changes, table reference and [CC BY 4.0 terms](https://www.apsc.gov.au/copyright).
The Commission excludes its logo and badge, the Commonwealth Coat of Arms,
trade marks and otherwise noted material. Do not imply endorsement.
The [disclaimer](https://www.apsc.gov.au/disclaimer) gives no guarantee of currency or accuracy.

---
name: au-job-vacancies
description: "Look up Australian job vacancy estimates by state and territory from the latest ABS Job Vacancies survey. Returns original total, private and public sector estimates in thousands. Excludes individual job ads, seasonal adjustments and forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Australian Bureau of Statistics"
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
  thecolab.source_url: "https://www.abs.gov.au/statistics/labour/jobs/job-vacancies-australia/latest-release"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Job vacancies by state and territory

From the skill folder, read all jurisdictions or select one abbreviation.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --state QLD --json
```

Choose NSW, VIC, QLD, SA, WA, TAS, NT or ACT. The figures are ABS survey
estimates in **thousands of vacancies**, on an original (unadjusted) basis.
Use the published total. The rounded private and public figures may differ
slightly from it when added. These figures cannot identify open jobs.

Quote the reference month in `meta.latest_data`, the units and adjustment
basis. Distinguish the release date and scheduled next release from the
reference month. The date check uses Australia/Sydney (AEST or AEDT).
Retrieval time is UTC. `meta.total` counts jurisdictions, while each
result's `total` is the published vacancy estimate.

Source: Australian Bureau of Statistics, [Job Vacancies, Australia](https://www.abs.gov.au/statistics/labour/jobs/job-vacancies-australia/latest-release).
The [ABS copyright notice](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
applies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) to these
published tables. Exceptions include logos, trademarks, microdata and
third-party content. Figures are selected and reformatted. See
[source notes](references/source-notes.md) for validation details.

---
name: au-recruitment-survey
description: "Look up Australian monthly employer recruitment activity, hiring difficulty and expected staff increases by region type and business size from the Jobs and Skills Australia survey. Excludes individual vacancies and state estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Jobs and Skills Australia"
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
  thecolab.source_url: "https://www.jobsandskills.gov.au/data/recruitment-experiences-and-outlook-survey"
  thecolab.allowed_domains: "www.jobsandskills.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian employer recruitment survey

Use the [Recruitment Experiences and Outlook Survey](https://www.jobsandskills.gov.au/data/recruitment-experiences-and-outlook-survey)
for monthly hiring activity, difficulty and hiring expectations. Run from this directory.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --month 2022-01 --json
```

The default is the latest survey month. Use `--month YYYY-MM` for one historical
month in the current release. The outlook series begins in April 2020, activity
in June 2020 and difficulty in August 2020. These are Australian calendar months
without a time zone. Retrieval time is UTC.

- Report the month, indicator, employer group, base and percentage. Recruitment
  covers employers recruiting now or in the previous month. Difficulty uses
  **only recruiting employers** and concerns their most recent recruitment
  round in the previous month. Expected growth is the share of all employers
  expecting to increase staff over the next three months.
- Report Australia, capital cities, rest of state areas and business sizes
  separately. These groups overlap. The survey targets employers with five or
  more staff, excludes many government organisations and is weighted without
  seasonal adjustment. Results around the holidays can be volatile.
- Preserve `small_sample` (*) for 50 to 124 responses. `not_published` (n.p.)
  gives a null percentage, including for groups of 49 or fewer and months
  without collection such as January 2026. Never substitute zero.
- Report `stale_warning`, `partial` and named skips if present. See the workbook
  Information tab for survey exclusions and [source notes](references/source-notes.md)
  for coverage and errors.

Credit **© Commonwealth of Australia** and reproduce `meta.attribution` with
the workbook link. The figures are selected and converted to percentages.
The [copyright and disclaimer](https://www.jobsandskills.gov.au/copyright-and-disclaimer)
and workbook specify [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
with exceptions including the Coat of Arms, logos, trade marks, images, third-party
material and items marked otherwise. Check the site's linking, framing and
reformatting conditions before republishing.

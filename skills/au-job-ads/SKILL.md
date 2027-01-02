---
name: au-job-ads
description: "Look up Australian online job ads by four-digit ANZSCO occupation, month and state or territory in the Jobs and Skills Australia Internet Vacancy Index. Unadjusted three-month averages, including published totals. Excludes individual job listings and ABS vacancy estimates."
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
  thecolab.source_url: "https://www.jobsandskills.gov.au/data/internet-vacancy-index"
  thecolab.allowed_domains: "www.jobsandskills.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australia’s Internet Vacancy Index by occupation

Read the latest [Jobs and Skills Australia state and territory workbook](https://www.jobsandskills.gov.au/data/internet-vacancy-index)
from this folder. The default shows the published national and state totals.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --occupation "registered nurses" --state NSW --json
python3 scripts/cli.py --occupation 7213 --month 2026-10 --json
```

- Use a four-digit ANZSCO code, case-insensitive title substring or
  `--occupation all` for occupation rows without totals. Use `--state`
  with Australia, a full state or territory name, or a code (AUST,
  ACT, NSW, NT, QLD, SA, TAS, VIC or WA). Titles accept “&” for “and”.
  Omit the state for all nine geographies.
- The selected month ends a **three-month moving average of online job
  advertisements**. Report the month, geography and occupation or total.
  These data are unadjusted. The seasonally adjusted headline on the
  web page is a different series. Occupation coding errors and variation
  in online advertising coverage matter. Avoid inferring hiring, shortages
  or individual vacancies.
- `average_ads` can be fractional. A suppressed row has a null value and
  may lack a code. Try a title search for such rows. Preserve the difference
  between suppression and zero. Never sum national and state results.
- Use `--month YYYY-MM` for an earlier calendar month in the current workbook.
  Calendar months have no time zone. `earliest_data` and `latest_data`
  bound the available months. Retrieval time is UTC. Report any stale warning, the returned
  count and workbook total, and any skipped rows by name. A miss in a
  partial result covers only the verified rows.

Credit **© Commonwealth of Australia**, Jobs and Skills Australia, and
link to the workbook. The [copyright and disclaimer](https://www.jobsandskills.gov.au/copyright-and-disclaimer)
apply [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exclusions
for third-party material, the Coat of Arms, trade marks, images and photos.
The site also specifies conditions for linking and framing. This lookup
selects and rounds figures as described in the [source notes](references/source-notes.md).

Jobs and Skills Australia robots.txt excludes dashboards but allows these release pages and downloads.

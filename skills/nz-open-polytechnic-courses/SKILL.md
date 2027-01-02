---
name: nz-open-polytechnic-courses
description: "Look up a New Zealand Open Polytechnic course by its public course URL or slug. Read monthly availability, enrol-by, start and end dates and published course costs, duration, level, credits and workload. No applications, eligibility decisions or withdrawal deadlines."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Open Polytechnic of New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.openpolytechnic.ac.nz/qualifications-and-courses/"
  thecolab.allowed_domains: "www.openpolytechnic.ac.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Open Polytechnic course intakes

Use an individual course link from [Open Polytechnic](https://www.openpolytechnic.ac.nz/qualifications-and-courses/).
Supply its public URL or the final lowercase code-and-title slug. Code
alone, qualification pages and applications are outside scope. Run from
this directory.

```bash
python3 scripts/cli.py accy5101-introduction-to-accounting-and-taxation
python3 scripts/cli.py https://www.openpolytechnic.ac.nz/qualifications-and-courses/bit501-business-concepts-and-communications/ --json
```

Report the course name, code, source, UTC retrieval time, calendar
period, counts, skipped months and warnings. Quote the published enrol-by,
start and end dates (Pacific/Auckland). Month years follow the January
marker in the 12-month calendar. Page update time is unknown. A month
marked unavailable has no intake dates. A skipped month is unknown.
The published label does not guarantee open enrolment, an available
place or eligibility. Never roll a passed deadline forward.

Keep NZ Domestic and NZ International costs separate and preserve the
dollar sign (NZD assumed). Figures are approximate fees only. The fee
year is unspecified. Extra materials, travel and other costs may apply.
An explicit zero is a displayed amount only. Null means unknown.
Report the published level, credits, duration in weeks and approximate
hours per week when available. Null means unknown. For withdrawal dates
use the separate nz-open-polytechnic-dates skill with the exact start
and duration_weeks. Teaching weeks can differ from course duration.

Invalid input and missing pages exit 2, blocked access 4, network
failures 5 and unverifiable calendars 6. Observe retry delays.

© Open Polytechnic of New Zealand. The [website terms](https://www.openpolytechnic.ac.nz/website-terms-and-conditions-of-use/)
prohibit commercial exploitation. Reproduce accurately and unchanged
with the source and copyright acknowledged. Avoid derogatory or misleading
use. Excludes third-party content, branding and media. See the
[copyright statement](https://www.openpolytechnic.ac.nz/about-us/about-open-polytechnic/disclaimer-and-copyright-statement/)
for fair dealing and permissions and [source notes](references/source-notes.md)
for coverage.

---
name: nsw-selective-dates
description: "Check NSW, Australia selective high school Year 7 and opportunity class Year 5 application dates, placement tests, make-up tests, school choice deadlines and submission notices. No applications, eligibility decisions or individual test dates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "education"
  thecolab.source_owner: "NSW Department of Education"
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
  thecolab.source_url: "https://education.nsw.gov.au/schooling/parents-and-carers/choosing-a-school-setting/selective-high-schools/application-process"
  thecolab.allowed_domains: "education.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW selective school and opportunity class dates

Check the [NSW Department of Education application page](https://education.nsw.gov.au/schooling/parents-and-carers/choosing-a-school-setting/selective-high-schools/application-process)
from this directory with Python 3.10+ and network access.

```bash
python3 scripts/cli.py --entry shs
python3 scripts/cli.py --entry oc --activity "class placement test" --json
python3 scripts/cli.py --activity "make-up"
python3 scripts/cli.py --json
```

Choose `shs` for selective high school Year 7 or `oc` for opportunity
class Year 5. Filter by case-insensitive text in the activity. Both
`makeup` and `make-up` work. For scheduled test days use `school placement test`
or `class placement test`. The shorter `placement test` also matches
adjustment deadlines. Without filters both key date tables are included.

- Give the program and entry year separately from the NSW calendar dates.
  Include the complete activity wording. A pair of test dates describes
  the scheduled days. Students attend one allocated day.
- Include `submission_notices`, including maintenance or suspension dates
  and the late application notice when published. Opening and closing dates alone cannot
  confirm whether applications are available now. No individual test day,
  eligibility check, applications or Years 8 to 11 information.
- Cite the source URL, page update (`latest_data`, Sydney offset), UTC
  retrieval time, matched and total activity counts, and skipped rows
  when partial. A miss with unreadable candidate rows exits 6.
- Exit 2 means invalid input or no match in readable activities, 3 missing time zone data,
  4 blocked, 5 unavailable and 6 unverifiable data. Include any old schedule warning.

© State of New South Wales (Department of Education), 2023.
[Department copyright](https://education.nsw.gov.au/rights-and-accountability/copyright)
provides [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) for
covered material including commercial use. Exclusions apply, including
third-party content. Extracted and reformatted. MIT covers the code.
See [source notes](references/source-notes.md).

An intake table without activity rows exits 6. Deadlines remain unknown.

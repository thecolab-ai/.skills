---
name: canterbury-university-dates
description: "Look up University of Canterbury key dates in New Zealand by date, calendar year or event text, including lectures, exams, results, refunds and university closures. Excludes individual courses, enrolment applications and personal exam timetables."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "education"
  thecolab.source_owner: "University of Canterbury"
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
  thecolab.source_url: "https://www.canterbury.ac.nz/study/study-support-info/dates-and-timetables/key-university-dates"
  thecolab.allowed_domains: "www.canterbury.ac.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# University of Canterbury key dates

Read the [UC timeline](https://www.canterbury.ac.nz/study/study-support-info/dates-and-timetables/key-university-dates) for published semester and summer school dates, breaks, closures, examination periods, results and refund deadlines.

```bash
python3 scripts/cli.py --year 2027 --search examination
python3 scripts/cli.py --search refund --json
python3 scripts/cli.py --on 2027-01-01 --json
python3 scripts/cli.py --json
```

Search matches part of the event text, ignoring case, accents, quotes and dash styles. Exams and examinations match each other, as do Semester 1 and Semester One or Semester 2 and Semester Two. The year selects a timeline heading. A December break ending in January belongs to the December year. Use `--on YYYY-MM-DD` alone to find all published ranges covering a day, including breaks that started in the previous year. Read the exceptions before describing that day. Combining filters requires all to match. Omit all filters to read the entire visible timeline. UC removes older dates, so even a complete read may cover only part of a calendar year.

Keep the printed date and event wording together, including exceptions to exam periods. The inclusive start and end dates use Pacific/Auckland. An event has ended only when the end date has passed there. Dates are subject to change and individual programmes and courses can vary. This lookup cannot establish an individual exam date, fee refund or enrolment deadline.

Include the page link, modification date, UTC retrieval time, returned and source counts, warnings and skipped entries. See [source notes](references/source-notes.md) for coverage and errors.

[UC copyright](https://www.canterbury.ac.nz/about-uc/corporate-information/privacy-copyright-official-information/copyright) applies. UC requires prior express written permission for copying, distribution or commercial use of webpage material. Check your permission before use. The code licence covers no UC content.

A year heading and calendar link alone cannot confirm an empty year. Report any missing years with the verified dates. An inconclusive search exits 6.

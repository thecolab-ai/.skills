---
name: auckland-university-deadlines
description: "Look up University of Auckland undergraduate application closing dates in New Zealand by intake year, semester and programme, including international exceptions. No postgraduate dates, enrolment deadlines or admission decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "education"
  thecolab.source_owner: "University of Auckland"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.auckland.ac.nz/en/study/applications-and-admissions/how-to-apply/undergraduate-application-closing-dates.html"
  thecolab.allowed_domains: "www.auckland.ac.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Undergraduate application dates

Read the University’s [undergraduate dates](https://www.auckland.ac.nz/en/study/applications-and-admissions/how-to-apply/undergraduate-application-closing-dates.html)
from this skill folder.

```bash
python3 scripts/cli.py --programme Nursing
python3 scripts/cli.py --year 2027 --semester 2
python3 scripts/cli.py --year 2028 --programme Pharmacy --json
```

- Year and semester refer to intake. Deadlines may fall in the
  previous calendar year. Use the full applicant wording. Programme
  matches a substring ignoring case and macrons. Check all matching
  rows for exceptions, especially international Nursing.
- Omit filters for the complete page. Semester Two includes general
  deadlines for programmes with an intake. Programme availability is
  unknown. An absent programme does not imply it has no deadline.
- Give NZ calendar dates, source link and UTC retrieval time.
  The page update date and cutoff times are unknown. Past dates
  compare with the retrieval day in Auckland. Late consideration
  depends on the programme and available places. Special admission
  also has a 1 December deadline. Check the source for conditions.
- Never decide admission, late acceptance or availability. Excludes
  postgraduate deadlines, enrolment and submission of applications.

Credit © University of Auckland. Its [copyright terms](https://www.auckland.ac.nz/en/copyright.html)
limit use of University-owned material to not-for-profit education or
private research and study, with acknowledgement and no alteration.
Commercial use or sale requires written permission. Third-party rights
are separate. The University may withdraw permission.

See [source notes](references/source-notes.md).

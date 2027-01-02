---
name: auckland-university-dates
description: "Check University of Auckland academic dates in New Zealand by term code. Returns semesters, quarters, Summer School, breaks, lecture end dates and exam periods. No individual exam slots or application deadlines."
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
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.auckland.ac.nz/en/students/academic-information/important-dates.html"
  thecolab.allowed_domains: "www.auckland.ac.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# University of Auckland academic dates

List the [current calendar](https://www.auckland.ac.nz/en/students/academic-information/important-dates.html)
from this folder. Use a four-digit code from that list for a single term.
The example code is for Semester One 2027 and will expire as the page rolls forward.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --term 1273
```

Cite the university, term heading, year, code, section URL and UTC
retrieval time. Report the published event and date wording unchanged,
including TBC. No publication or update timestamp is given.

- Dates are local calendar dates in Pacific/Auckland. The ISO fields give
  the first and last printed dates, using the heading year where omitted.
  A single printed day repeats in both fields. A break start alone gives
  no duration. A past flag means the last printed day has passed.
- Keep out-of-term entries with their published heading. A break can
  follow the term or a holiday may precede it. Flag these when reporting.
  Individual exam schedules and course exceptions are outside scope.
- Include coverage totals, partial state, skipped rows, missing events and
  unreadable terms. Unknown codes and invalid input exit 2, blocked access
  4, network failure 5 and unverifiable calendars 6.

© University of Auckland. Under its [copyright terms](https://www.auckland.ac.nz/en/copyright.html),
use clearly university-owned material only for private research and study
or not-for-profit education, unchanged and with ownership acknowledged.
Commercial use or sale requires written permission from the rights owner.
Third-party material requires separate authorisation.
See [source notes](references/source-notes.md).

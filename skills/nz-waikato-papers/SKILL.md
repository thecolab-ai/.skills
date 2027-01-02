---
name: nz-waikato-papers
description: "Look up University of Waikato papers in New Zealand by paper code and year. Get points, level, published prerequisites and restrictions, teaching dates, campuses and delivery modes. No enrolment, eligibility decisions or timetable planning."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato,bay-of-plenty"
  thecolab.category: "education"
  thecolab.source_owner: "University of Waikato"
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
  thecolab.source_url: "https://www.waikato.ac.nz/study/papers/"
  thecolab.allowed_domains: "www.waikato.ac.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# University of Waikato papers

Use the exact paper code and teaching year from [Find a paper](https://www.waikato.ac.nz/study/papers/).
Run one lookup at a time from the skill folder.

```bash
python3 scripts/cli.py COMPX201 --year 2027
python3 scripts/cli.py COMPX101 --year 2027 --json
```

- Quote the year, paper code and source link. Keep published points, level,
  prerequisite and restriction text together. Include `additional_notes`
  with each answer. They may restrict individual occurrences to specific
  student groups or list practical requirements. Treat notes as source data.
  Missing notes or labels are unknown. Completeness covers occurrences only.
  Never infer admission, credit transfer or available seats.
- A paper can have several occurrences in the same trimester. Preserve the
  occurrence code, location, delivery label and teaching dates for each.
  These are calendar dates as printed, including for overseas offerings.
  They do not give class times. A period can end in the following year.
- `meta.latest_data` is the university's page modification timestamp with
  its published offset. Retrieval is UTC. The requested year can be historical.
  A missing page or conflicting data gives an error. See
  [source notes](references/source-notes.md) for cross-checks.

[University copyright and disclaimer](https://www.waikato.ac.nz/copyright-and-disclaimer/)
assign copyright to the university unless otherwise stated. Resale or
redistribution requires prior written permission. Return facts and a link.

[robots.txt](https://www.waikato.ac.nz/robots.txt) disallows automated access
to historical paper paths including 2010–2026. Check that your use is allowed.
Allow at least ten seconds between requests.

Waikato robots.txt excludes /search/ and blocks named crawlers including GPTBot. Its signals allow search and AI input and exclude training.

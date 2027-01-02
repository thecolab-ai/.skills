---
name: nt-school-terms
description: "Look up student and teacher term dates by year for most Northern Territory government schools in Australia. Includes the Gunbalanya exception and separate calendar link when listed. Excludes holiday calculations, school closures and non-government dates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "education"
  thecolab.source_owner: "Northern Territory Government"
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
  thecolab.source_url: "https://nt.gov.au/learning/primary-and-secondary-students/school-term-dates-in-nt"
  thecolab.allowed_domains: "nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory government school terms

Run in this skill directory. Choose a year from the
[NT Government tables](https://nt.gov.au/learning/primary-and-secondary-students/school-term-dates-in-nt).

```bash
python3 scripts/cli.py 2027 --json
python3 scripts/cli.py 2028
```

- **Gunbalanya School has a separate flexible school year.** Give the
  `gunbalanya_pdf` link if available. Null means unknown. Never apply
  the general table to this school or to non-government schools.
- Keep student and teacher dates separate. The first three terms have
  one common finish date each. Term 4 lists both finish dates.
  No holiday ranges, individual closures or regional holidays are inferred.
- Calendar dates use Australia/Darwin (ACST, UTC+9:30 year-round).
  Cite the year and page modification date (`latest_data`).
  Retrieval time is UTC. A page over 365 days old or with no remaining
  current or future year is flagged as potentially stale.

[NT Government copyright and disclaimer](https://nt.gov.au/page/copyright-disclaimer-and-privacy)
restrict reproduction and reuse to permitted fair dealing for private
study, research, criticism or review, or express Creative Commons terms.
No general commercial reuse or open licence was identified for this page.
Limit use accordingly. Verify changes with the source.
See [source notes](references/source-notes.md).

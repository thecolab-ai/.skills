---
name: waikato-hall-fees
description: "Check University of Waikato Hamilton accommodation fees for 2027, including weekly and total costs by room and contract length and separate charges. New Zealand. No Tauranga rates, availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.place: "hamilton"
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
  thecolab.source_url: "https://www.waikato.ac.nz/students/accommodation/hamilton/"
  thecolab.allowed_domains: "www.waikato.ac.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# University of Waikato hall fees in Hamilton

Read the university's 2027 accommodation tables for one hall. Run from
this directory. Leave **at least 10 seconds between requests** per
[robots.txt](https://www.waikato.ac.nz/robots.txt).

```bash
python3 scripts/cli.py student-village
python3 scripts/cli.py orchard-park --weeks 37 --json
```

- The supported hall codes are `student-village`, `college-hall`,
  `bryant-hall`, `orchard-park`, `bleakley-place-apartments` and
  `silverdale-road-apartments`. Use `--weeks` for 18, 37 or 50 weeks.
  All commands take `--json`.
- Give the room, catering, contract weeks and both printed NZD amounts.
  The university limits 18-week contracts to students enrolled for
  one trimester. Keep additional charges separate, including optional
  items. Their table has no independent year. Check the hall page for
  conditions. No Tauranga rates, calculations, availability or bookings.
- **Flag conflicts.** For example, the published Orchard Park studio
  and Bleakley Place ensuite totals differ from their weekly rates times
  the weeks shown. Keep both as disputed figures. Never substitute a
  calculated amount. Confirm with the university.
- Cite the page, its modification time with NZ offset and UTC retrieval
  time. Report returned and readable contract counts, conflicts and
  skipped entries. A skipped table or column can cover multiple terms.
  Each hall has one page. No match or invalid input exits 2, access
  limits 4, network failures 5 and unverifiable pages 6.

© [University of Waikato](https://www.waikato.ac.nz/copyright-and-disclaimer/).
Resale or redistribution requires prior written permission. Return facts
and the source link. MIT covers the code. See [source notes](references/source-notes.md).

Waikato robots.txt excludes /search/ and blocks named crawlers including GPTBot. Its signals allow search and AI input and exclude training.

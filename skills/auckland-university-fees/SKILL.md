---
name: auckland-university-fees
description: "Look up University of Auckland undergraduate fees in New Zealand for 2027 by programme and domestic or international table. Returns estimated tuition ranges, point load and Student Services Fee basis. No individual bills, residency tests or conjoint estimates."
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
  thecolab.source_url: "https://www.auckland.ac.nz/en/study/fees-and-money-matters/tuition-fees/domestic-student-fees/undergraduate-domestic-fees.html"
  thecolab.allowed_domains: "www.auckland.ac.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# University of Auckland undergraduate fees

Choose a published table and optional case-insensitive portion of a
programme label. Run from this skill folder.

```bash
python3 scripts/cli.py domestic --programme 'Bachelor of Arts'
python3 scripts/cli.py international --programme 'Study Abroad'
python3 scripts/cli.py international --programme Medicine --json
```

- Cite the 2027 [domestic](https://www.auckland.ac.nz/en/study/fees-and-money-matters/tuition-fees/domestic-student-fees/undergraduate-domestic-fees.html)
  or [international](https://www.auckland.ac.nz/en/study/fees-and-money-matters/tuition-fees/international-student-fees/undergraduate-international-fees.html)
  page and UTC retrieval time. The update date is unknown. All rows
  on the selected 2027 table are checked. No paging.
- Quote the programme wording including year restrictions, NZD range
  and point load together. The standard estimate is annual tuition
  for 120 points with a separate Student Services Fee. Study Abroad
  covers one semester of 60 points including that fee.
- If a warning appears, report the fee as unknown. Do not interpret
  `source_display` as a verified amount. The domestic certificate
  footnote references 2026 and the international medicine figure has
  inconsistent punctuation. See [source notes](references/source-notes.md).
- No fee arithmetic, student classification, fees-free decisions or
  estimates of a specific person's bill. Conjoint loads can differ.

Credit © University of Auckland. Its [copyright terms](https://www.auckland.ac.nz/en/copyright.html)
limit use of University-owned material to not-for-profit education or
private research and study, with acknowledgement and no alteration.
Commercial use or sale requires written permission. Third-party rights
are separate. The University may withdraw permission.

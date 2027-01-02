---
name: vic-social-housing
description: "Look up Victoria, Australia social housing waiting list figures for research. Returns new and transfer applications statewide or new applicants’ location preferences by waiting list area and bedroom count. No wait times or eligibility estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Homes Victoria, State of Victoria"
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
  thecolab.source_url: "https://www.homes.vic.gov.au/applications-victorian-housing-register-vhr"
  thecolab.allowed_domains: "www.homes.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victorian Housing Register

For limited research use. [Homes Victoria's copyright notice](https://www.homes.vic.gov.au/copyright)
permits limited copies under the Copyright Act 1968, including for research,
study, criticism, review or news reporting. It prohibits other reproduction,
adaptation and publication, particularly commercial use. Do not republish the
tables or use this skill for a commercial service.

Run from the skill folder.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --area "Geelong North District" --json
```

- Statewide results count approved applications on the register at the
  reporting quarter. New refers to applicants outside social housing.
  Transfers refer to residents seeking another property. These figures
  cannot establish how many applications arrived during the quarter.
- Use the exact preferred waiting list area (Broadband) name, ignoring
  case and accents and dropping trailing asterisks. Report all matches. These areas can span several
  suburbs. The area result reports **location preferences on new
  applications only**, by priority access or register of interest and
  approved bedroom size. Each application can list up to five areas
  without ranking. Never equate preferences with households or add them
  to statewide applications. Keep `< 5` as suppressed. Do not infer it.
- Quote [Homes Victoria](https://www.homes.vic.gov.au/applications-victorian-housing-register-vhr),
  the source URL, quarter ending month (`latest_data`), UTC retrieval time
  and warnings. No wait times, housing availability or eligibility decisions.

See [source notes](references/source-notes.md) for quarter checks and errors.

Robots.txt excludes search pages from crawling and allows the register page and workbook.

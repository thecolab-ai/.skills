---
name: au-fair-work-litigation
description: "Search Australian Fair Work Ombudsman litigation outcomes by financial year, party or proceeding. Returns listed dates, penalty wording and court decision citations. Excludes ongoing cases, undertakings and legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Fair Work Ombudsman"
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
  thecolab.source_url: "https://www.fairwork.gov.au/about-us/compliance-and-enforcement/litigation"
  thecolab.allowed_domains: "www.fairwork.gov.au,creativecommons.org,www.austlii.edu.au,www8.austlii.edu.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Fair Work Ombudsman litigation outcomes

Search the [annual litigation pages](https://www.fairwork.gov.au/about-us/compliance-and-enforcement/litigation)
using the financial year's July start year, from 2022 through the current year.

```bash
python3 skills/au-fair-work-litigation/scripts/cli.py --year 2025 --search Printpot
python3 skills/au-fair-work-litigation/scripts/cli.py --year 2024 --search "ESR Group" --json
```

- Omit `--search` for the whole year. A case-insensitive substring matches a
  case heading, nature of proceedings or decision text. A mention alone does
  not establish a party's role.
- Quote the whole heading with the listed date, proceedings, AUD penalty
  wording and decision. Retain warnings and qualifications. No amount is
  inferred or allocated between parties. An empty decision link list can
  accompany a citation or an ex tempore decision. Links are not fetched.
- Include title, source URL, page update date (`latest_data`), UTC retrieval
  time, licence notice, matching count and annual entry count. Disclose
  `partial` and skipped headings. Each year is one page. Newer outcomes,
  appeals and current compliance are unknown. An absent entry cannot rule
  out other names or years.
- Exit 2 means invalid input or no match, 3 missing time zone, 4 blocked or
  limited, 5 unavailable and 6 changed or unverifiable data. The current
  year's page may be unavailable before publication.

© Fair Work Ombudsman www.fairwork.gov.au ·
[Attribution-NonCommercial 4.0 International](https://creativecommons.org/licenses/by-nc/4.0/legalcode.en).
Data is extracted, reformatted and optionally filtered.
The [copyright statement](https://www.fairwork.gov.au/website-information/copyright)
excludes third-party material, marks, branding and site design, restricts
commercial reuse and prohibits implying endorsement.

See [source notes](references/source-notes.md) for parsing and access details.

Fair Work’s robots.txt excludes search pages. This lookup reads the annual listing directly.

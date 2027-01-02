---
name: au-fair-work-undertakings
description: "Look up Australian employers in Fair Work Ombudsman enforceable undertakings by financial year from July 2022 and optional name. Returns undertaking month, published back-pay summaries and links to documents and media releases. Excludes litigation, ACCC cases and current compliance assessments."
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
  thecolab.source_url: "https://www.fairwork.gov.au/about-us/compliance-and-enforcement/enforceable-undertakings"
  thecolab.allowed_domains: "www.fairwork.gov.au,creativecommons.org"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Fair Work Ombudsman enforceable undertakings

Use the July start year. For example, 2025 covers July 2025 through June 2026.

```bash
python3 skills/au-fair-work-undertakings/scripts/cli.py --year 2025 --name Westpac
python3 skills/au-fair-work-undertakings/scripts/cli.py --year 2026 --json
```

- Choose one financial year from July 2022 through the current year (Sydney calendar). Optional `--name` matches a case-insensitive substring in employer headings only. Joint headings count once and can refer to several businesses.
- Return the full matching list, undertaking month, summary, files including schedules and any media release links. The script does not open attachments. An empty media list means no release link in that section. Preserve the wording around AUD amounts, estimates, interest and superannuation.
- Show the source title, URL, licence notice, page update date and UTC retrieval time. The update date applies to the whole page. Further updates and completeness beyond that page are unknown. An undertaking does not establish current compliance. A missing heading cannot rule out other names or years.
- Exit 2 for invalid input or no match, 4 for access limits, 5 for unavailable pages and 6 for unverifiable content. A new year's page may be unavailable until the first entry.

[Fair Work Ombudsman annual lists](https://www.fairwork.gov.au/about-us/compliance-and-enforcement/enforceable-undertakings) · © Fair Work Ombudsman www.fairwork.gov.au · [Attribution-NonCommercial 4.0 International](https://creativecommons.org/licenses/by-nc/4.0/legalcode.en). Data is extracted, reformatted and optionally filtered. Keep these notices, the source title and annual URL with results. The [copyright statement](https://www.fairwork.gov.au/website-information/copyright) excludes third-party material, marks, branding and site design, restricts commercial reuse and prohibits implying endorsement.

See [source notes](references/source-notes.md) for parsing and access details.

Fair Work’s robots.txt excludes search pages. This lookup reads the annual listing directly.

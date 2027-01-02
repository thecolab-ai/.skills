---
name: vic-liquor-licences
description: "Look up a Victorian liquor licence by venue, number, postcode or suburb in Australia. Read the latest monthly Liquor Control Victoria spreadsheet for licence types, locations and published trading hours. Excludes real-time status and applications."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Melbourne zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Liquor Control Victoria"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.vic.gov.au/victorian-liquor-licences-location"
  thecolab.allowed_domains: "www.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victorian liquor licences

Read the latest [monthly report](https://www.vic.gov.au/victorian-liquor-licences-location)
from Liquor Control Victoria. Run from this directory.

```bash
python3 scripts/cli.py --venue "Ballarat Golf Club" --json
python3 scripts/cli.py --number 32288531
python3 scripts/cli.py --suburb Jolimont --postcode 3002 --limit 3 --json
```

- Supply at least one filter. Match part of the trading name or the exact
  suburb, ignoring case. Numbers use eight digits, postcodes four. Filters
  combine with AND. Check all matches as a venue may hold several licences.
- Quote the report date (`meta.latest_data`), licence number, category and
  original Trading Hours wording together. That column may repeat the category.
  Times are local to Victoria (AEST or AEDT). The report does not establish
  opening hours, full licence conditions or current status. Use the
  [current licence search](https://www.vic.gov.au/liquor-data) for newer information.
- Patron capacity is in people when published. Blank cells are unknown.
  Results omit licensees, street and postal addresses and coordinates.
- Each query downloads and checks the entire workbook. `--limit` (1–100,
  default 20) returns the first matching records in report order. Report
  `matched`, `returned` and `truncated` together. No match exits 2 and
  does not establish absence of a licence.

## Source and reuse

[Victoria's copyright notice](https://www.vic.gov.au/copyright) specifies
**© Copyright State Government of Victoria** under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
excluding images, branding and third-party material. Acknowledge the State
and indicate changes. The CLI filters columns and rows. The fixtures are
trimmed extracts with the example rows renumbered.

[robots.txt](https://www.vic.gov.au/robots.txt) disallows automated access to
this path for spreadsheet downloads. Check that your use is allowed.
See [source notes](references/source-notes.md) for parsing, limits and tests.

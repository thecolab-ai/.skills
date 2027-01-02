---
name: hobart-salamanca-market
description: "Find stallholders and site numbers on the dated Saturday roster for Salamanca Market in Hobart, Tasmania, Australia. Includes shared sites, Plaza labels and the map link. No confirmation of attendance or full casual vendor directory."
license: MIT
compatibility: "Requires Python 3.10+, system time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.place: "hobart"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Salamanca Market, City of Hobart"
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
  thecolab.source_url: "https://www.salamancamarket.com.au/About-us/Stallholders-trading-this-Saturday"
  thecolab.allowed_domains: "www.salamancamarket.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Salamanca Market Saturday roster

Read the City of Hobart's [dated roster](https://www.salamancamarket.com.au/About-us/Stallholders-trading-this-Saturday) for Salamanca Market in one public request. The market publishes a list early each week and updates it on Friday afternoon. The list can change again.

```sh
python3 skills/hobart-salamanca-market/scripts/cli.py --json
python3 skills/hobart-salamanca-market/scripts/cli.py --name "7K Distillery"
python3 skills/hobart-salamanca-market/scripts/cli.py --site "Plaza 10" --json
```

Name searches use substrings and accept `and` for `&`. Searches ignore case, accents, quotes, extra spaces and dash styles. Site searches require the full label, including prefixes such as Plaza. Keep the dash in a range such as `269–270`. Dotted labels are strings. Do not split them or interpret them as decimal numbers. Several stallholders can share a site. Examples depend on the weekly roster.

- Retain the market date and any warning. `meta.latest_data` is the published Saturday in Australia/Hobart (AEST or AEDT), with its relation to the local calendar day. A past roster gives no information about next Saturday.
- `meta.listed` counts verified entries before filtering. Report any skipped rows in `meta.warning`. When linked, `meta.casual_directory_url` points to the separate list of approved casual traders for all dates. This list cannot confirm attendance or absence.
- `meta.retrieved_at` is UTC. Optional links point to the listed page and market map PDF. The skill only fetches the dated roster.

© Salamanca Market. The [City of Hobart website disclaimer](https://www.hobartcity.com.au/Council/About-Council/Governance-and-transparency/Website-disclaimer) specifies personal use and requires express written consent for direct reproduction in another format, document, website or application. See [source notes](references/source-notes.md).

The market’s robots.txt excludes the market map page and selected other paths, leaving the dated roster accessible.

An intact dated roster with column headings and an empty body exits 0. Attendance is unknown.

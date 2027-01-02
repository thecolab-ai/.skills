---
name: au-fish-stocks
description: "Read historical Australian fish stock status by species, stock and jurisdiction from the Status of Australian Fish Stocks reports. Includes published assessment indicators. No current stock estimates, fishing rules or sustainability advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Fisheries Research and Development Corporation"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://fish.gov.au/reports/species"
  thecolab.allowed_domains: "fish.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Status of Australian Fish Stocks

Look up one historical report. Run from this skill directory.

```sh
python3 scripts/cli.py barramundi --stock "South-East Coast"
python3 scripts/cli.py snapper --json
```

- Use the exact final path segment of a [species report](https://fish.gov.au/reports/species).
  Optional `--stock` matches part of a stock name ignoring case. One
  report page covers all listed jurisdictions, including shared stocks.
  The directory can rate-limit access. The CLI goes directly to a report.
- Cite species, publication month, source link and UTC retrieval.
  Keep stock, jurisdiction, table label, indicators and warnings together.
  A blank indicator is unknown. The June 2023 Barramundi table lists
  South-East Coast as Negligible while the introduction calls it
  undefined. State both when reporting this stock.
- Reports can be years old. Assessments may use still older observations.
  No current condition, fishing permission, seafood advice or catch limits.

Attribute Fisheries Research and Development Corporation -
[CC BY 3.0 AU](https://creativecommons.org/licenses/by/3.0/au/).
Tables are filtered and reformatted. See the [copyright notice](https://fish.gov.au/copyright)
and [source notes](references/source-notes.md).

The site’s robots.txt excludes /search/ and /search? but permits the public listing pages.

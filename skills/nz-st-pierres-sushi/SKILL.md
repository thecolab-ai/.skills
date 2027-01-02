---
name: nz-st-pierres-sushi
description: "Look up St Pierre's Sushi New Zealand Sushi Value of the Day by weekday with the advertised price and pieces, or search the NZ menu for item names and sizes. Regular menu prices, allergens and branch availability are unknown."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "St Pierre's Sushi"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://stpierres.co.nz/menu"
  thecolab.allowed_domains: "stpierres.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# St Pierre's Sushi NZ

Run from the skill folder. No authentication required.

```bash
python3 scripts/cli.py --day Wednesday --json
python3 scripts/cli.py --search "Salmon Nigiri"
python3 scripts/cli.py --search "Value of the Day" --json
```

Omit filters for the full national menu. `--day` takes a full NZ weekday
(Pacific/Auckland) and selects that day's advertised value offer only.
`--search` matches a substring of the item name or category, ignoring case.
Filters combine. No match is an error. Add `--json` for structured output.

Keep the weekday with each offer. The homepage and menu can mark different
items as Today. Neither gives a publication date (`update_date` is null).
Quote the advertised rotation without promising an item is available now.
The same item can have a separate regular listing. Never apply the offer
price to it. Null price or size means unknown. Retrieval time is UTC.

The [menu](https://stpierres.co.nz/menu) and [homepage](https://stpierres.co.nz/)
state © St Pierre's Sushi, all rights reserved. No separate reuse terms are
linked there. Fixtures use trimmed markup and synthetic items. See
[source notes](references/source-notes.md) for consistency checks.

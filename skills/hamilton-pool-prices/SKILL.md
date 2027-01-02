---
name: hamilton-pool-prices
description: "Look up Waterworld and Gallagher Aquatic Centre prices in Hamilton, New Zealand. Returns entry, family passes, add-ons, concessions and fitness charges with conditions and conflicting prices flagged. No hours or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.place: "hamilton"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Hamilton City Council"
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
  thecolab.source_url: "https://www.hamiltonpools.co.nz/facilities/waterworld"
  thecolab.allowed_domains: "www.hamiltonpools.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hamilton Pools prices

Use the live Prices panels at [Waterworld](https://www.hamiltonpools.co.nz/facilities/waterworld#prices)
and [Gallagher Aquatic Centre](https://www.hamiltonpools.co.nz/facilities/gallagher-aquatic-centre#prices).
For facility details and partner pools see nz-council.
This site refuses some cloud servers. Run it from a home connection if blocked.

```bash
python3 skills/hamilton-pool-prices/scripts/cli.py waterworld --json
python3 skills/hamilton-pool-prices/scripts/cli.py gallagher --search family --json
python3 skills/hamilton-pool-prices/scripts/cli.py gallagher --search swimming --json
python3 skills/hamilton-pool-prices/scripts/cli.py waterworld --search student --json
```

Search labels, sections and conditions by phrase. Case, macrons, quotes
and dash styles are ignored. Concessionary notes match concessionary
lines and height notes match hydroslide add-ons. Searches for concession
card and hydrotherapy validity return multi-visit prices. Keep those notes
separate from single entries, trials and monthly passes in the same section.
Omit the filter for all sections at one centre. Each price includes its full label.
Keep its section name and notes with the answer, including add-on conditions,
height restrictions, included activities, visitor counts and pass validity.

- If `ambiguous` is true, report all matching prices and say the charge is
  unclear. At verification Gallagher displayed two different prices for
  exactly the same family description. Do not select one or infer another pass size.
- Quote the printed amount. Dollar amounts are NZD. Preserve Free and any
  `unit_note` when a symbol is missing. Times are local to Hamilton. They
  describe price categories only. No hours, lesson fees, bookings or totals
  for a party are provided.
- Give the source URL and UTC retrieval time. No price date is shown.
  `total` and `returned` count price lines before and after the filter.
  Each centre uses one page. When `partial` is true, report
  `skipped_count` and `skipped`. Unreadable price lines count towards `total` only.
- Exit 2 means invalid input or no match, 4 blocked or rate limited, 5
  connection failure and 6 unverified centre, fees or conditions.

© Hamilton City Council, all rights reserved. The [venue terms](https://www.hamiltonpools.co.nz/tandcs)
cover facility use. No open licence for the price panels was found.
Check permission before reuse. See [source notes](references/source-notes.md).

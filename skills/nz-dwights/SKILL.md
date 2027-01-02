---
name: nz-dwights
description: "Browse Dwights Outdoors New Zealand tent, tramping and camping gear collection pages for NZD sale and regular prices, from prices and online availability flags. No size, branch or member stock lookup."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Dwights Outdoors"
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
  thecolab.source_url: "https://dwights.co.nz/"
  thecolab.allowed_domains: "dwights.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dwights Outdoors

Read a New Zealand [collection](https://dwights.co.nz/collections/hiking-tents?country=NZ)
from this directory. Use the handle after `/collections/` in a Dwights URL.
Simple labels such as “Hiking Tents” also work when they map directly to
the hyphenated handle.

```bash
python3 scripts/cli.py sleeping-bags
python3 scripts/cli.py hiking-tents --page 3 --json
```

- Each call reads one page of the public grid, which may include accessories.
  Report the collection total and the page returned. Follow `next_page`
  until null. Only a single-page collection can be complete in one call.
  Report any skipped products. Some directory entries lack price cards.
- Quote `saving_nzd` only as the displayed saving, which can refer to a
  particular option. Preserve the offer label and any “from” qualifier.
  Original prices may
  be absent, even on clearance. Prices are NZD including GST unless
  otherwise stated. The cheapest variant can be unavailable.
- Use the online listing flag only. No individual sizes, stock quantities,
  branch availability, account benefits or shipping. Cite the link and
  UTC retrieval time. The site gives no listing update date.
- Invalid input or a page past the end exits 2, access limits 4, network failures 5
  and unreadable pages, wrong currency or changed pagination 6.

The [terms](https://dwights.co.nz/pages/terms-and-conditions) distinguish
public promotions from eligible members’ pricing and restrict commercial
purchasing through membership. No open data licence identified. MIT
covers the code. See [source notes](references/source-notes.md).

A complete first listing with a verified zero count exits 0. A missing count or conflicting rows remain source errors.

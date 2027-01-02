---
name: waikato-bus-fares
description: "Look up Waikato, New Zealand BUSIT fares for Hamilton central city and one to nine zones. Returns Bee Card and cash singles, concession prices, weekly caps and transfer rules. No trip pricing, zone mapping, concession eligibility, Thames Connector or Te Huia fares."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.category: "transport"
  thecolab.source_owner: "Waikato Regional Council"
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
  thecolab.source_url: "https://www.busit.co.nz/fares/"
  thecolab.allowed_domains: "www.busit.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "gated"
  thecolab.maintainer: "@adam91holt"
---

# Waikato bus fares

Read the [BUSIT fare table](https://www.busit.co.nz/fares/) from Waikato Regional Council.
Run from this skill directory. This site can refuse cloud servers. Use a home
connection if blocked.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --zones 1
```

Omit `--zones` for all ten rows. Use `central` for Hamilton's central city zone,
or a count of 1 through 9 zones travelled. The count is supplied by the user.
The table doesn't provide a trip price lookup from addresses or route numbers.

Amounts are source strings in NZD, including explicit FREE entries. The first
four price columns are single fares. Only the last three are weekly Bee Card
caps, Monday through Sunday in Pacific/Auckland time. Youth 5–18 is a cap
column. No separate youth single fare is stated in this table.

Preserve the conditions in `meta.note`, `cap_rule` and `transfer_rule` when
quoting prices. Under 5s need no Bee Card. The SuperGold concession requires
loading on a registered Bee Card. See [BUSIT concessions](https://www.busit.co.nz/fares/concessions/).
Exclude Te Huia and the [Thames Connector](https://www.busit.co.nz/regional-services/thames-connector/).
There is no published effective date here. Return the retrieval time and
treat current validity as unknown.

The [fare page footer](https://www.busit.co.nz/fares/) states © Waikato Regional
Council. All rights reserved. No open licence is stated. The MIT licence covers
code. See [source notes](references/source-notes.md) for parsing and failures.

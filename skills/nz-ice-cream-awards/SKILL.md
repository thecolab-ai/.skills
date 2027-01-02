---
name: nz-ice-cream-awards
description: "Look up New Zealand Ice Cream & Gelato Awards 2026 supreme champions, category champions and published medals by flavour, maker or category, including sorbet and dairy-free. Historical results only. The named gold list falls short of the announced count."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "NZ Ice Cream Association"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://nzicecreamandgelato.co.nz/awards-2026"
  thecolab.allowed_domains: "nzicecreamandgelato.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Ice Cream & Gelato Awards 2026

Search the [NZ Ice Cream Association results](https://nzicecreamandgelato.co.nz/awards-2026)
from this directory.

~~~sh
python3 scripts/cli.py --award supreme
python3 scripts/cli.py --search "Kiwi Sorbet Gold" --json
python3 scripts/cli.py --category "kids' choice" --award gold
~~~

Combine partial, case-insensitive entry and category searches with one of
supreme, champion (category trophy), gold, silver or bronze. A maker and
flavour share one entry field. Quote the medal heading independently of
any colour in the product name. A product can appear in several categories.

Report the year, source, UTC retrieval time and partial coverage warning.
The introduction reports 79 gold medals. Only 77 gold rows were visible
on verification. Missing listings cannot establish that an entry won nothing.
The page has no known update date. No newer editions, prices or stock.

No reuse terms or open licence were identified on the results page. Attribute
the association and check permission before commercial use or redistribution.
See [source notes](references/source-notes.md).

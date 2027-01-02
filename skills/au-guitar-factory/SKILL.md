---
name: au-guitar-factory
description: "Search Guitar Factory Parramatta in Australia by model or keyword for guitars, amps, effects, keyboards and accessories. Returns advertised AUD prices, crossed-out prices and stock labels. No guaranteed stock, delivery quotes or orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Guitar Factory Parramatta"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://guitarfactory.com.au/search"
  thecolab.allowed_domains: "guitarfactory.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Guitar Factory Parramatta prices and stock labels

Search the [Australian shop catalogue](https://guitarfactory.com.au/search)
by model or keyword. Return each full title and product link with the
displayed price, any crossed-out price, printed discount badge
(`discount_label`) and the exact stock label. The
shop can return loosely related products for model numbers or phrases.
Check the title before identifying a particular item.

```bash
python3 skills/au-guitar-factory/scripts/cli.py "Pacifica 012"
python3 skills/au-guitar-factory/scripts/cli.py DS-1 --json
python3 skills/au-guitar-factory/scripts/cli.py yamaha --page 2 --json
python3 skills/au-guitar-factory/scripts/cli.py "DS–1" --literal --json
```

- Searches fold accents, curly quotes and dash variants. Keep the model
  spelling from the title. For example, `PAC012` can return zero while
  `"Pacifica 012"` finds listings. Zero applies only to the sent query.
  Use `--literal` to reproduce a shop search with the original punctuation,
  internal spacing and accents. Keep the same option on subsequent pages.
- Amounts are displayed AUD strings including GST. Delivery and transit
  insurance are normally excluded. A crossed-out price is a separate
  display field, with no claim about past sales. No price or availability
  is guaranteed. Labels give no quantity, variant or pickup assurance.
- A request reads one page of up to 40 products. Pages start at 1.
  Follow `meta.next_page` until null. Report `total`, `returned`,
  `paging_complete` and any `partial` or skipped positions. The site
  appears to cap searches at 1,000. When `possibly_capped` is true,
  even the last page covers only that selection. Narrow the search.
- Results can move between requests. Listing update dates are unknown.
  Cite the search URL, product link and UTC retrieval time. A page past the end exits 2.

[Conditions of sale](https://guitarfactory.com.au/policies/terms-of-service)
cover GST, stock uncertainty and pricing errors. © Guitar Factory Parramatta.
No open licence identified. Check permission for republication or commercial
reuse. MIT covers the code. See [source notes](references/source-notes.md).

The shop's robots.txt restricts sorted, combined and multiply filtered collection URLs, while this lookup uses product search.

A confirmed empty first page exits 0 with `results: []`. Inconsistent results exit 6.

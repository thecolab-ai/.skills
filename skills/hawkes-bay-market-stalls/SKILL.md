---
name: hawkes-bay-market-stalls
description: "Search farmers’ market stallholders by name or category in Hastings and Napier, Hawke’s Bay, New Zealand. Returns directory entries and profile links. No weekly attendance, product stock, prices or market times."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "hawkes-bay"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Hawke’s Bay Farmers’ Market"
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
  thecolab.source_url: "https://hawkesbayfarmersmarket.co.nz/hawkes-bay-farmers-market-stallholders/"
  thecolab.allowed_domains: "hawkesbayfarmersmarket.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hawke’s Bay market stalls

Look up the market operator’s directory for [Hastings](https://hawkesbayfarmersmarket.co.nz/hawkes-bay-farmers-market-stallholders/) or [Napier Urban](https://hawkesbayfarmersmarket.co.nz/napier-urban-farmers-market-stallholders/). Each call reads one page. Leave at least three seconds between requests.

```sh
python3 scripts/cli.py hastings --category dairy-eggs
python3 scripts/cli.py napier --name coffee --json
```

- Omit filters to return every visible card for that market. `--name` matches a substring of the listed name, ignoring case and macrons. This cannot find a product unless its name is in the stallholder name.
- `--category` accepts `baked`, `beverage`, `dairy-eggs`, `food-to-go`, `fruit-vegetables`, `meat-poultry-fish`, `other`, `pantry` or `specialty`. It can be combined with a name. A stall may have multiple categories.
- Give the directory name, category labels and profile link. Always say the listing may be stale. Page modification dates do not confirm when vendors last updated their listings. A directory entry cannot establish attendance on any date, availability, prices or stock. No match leaves these unknown.

## Rights and checks

The [operator](https://hawkesbayfarmersmarket.co.nz/) asserts copyright © Hawke’s Bay Farmers’ Market. The [privacy policy](https://hawkesbayfarmersmarket.co.nz/privacy-policy/) gives no open reuse licence. Attribute the market and link to the profiles. The code licence does not cover directory content. [robots.txt](https://hawkesbayfarmersmarket.co.nz/robots.txt) requests a three-second crawl delay and disallows URLs containing a query string. Filters run locally.

See [source notes](references/source-notes.md) for parsing and limitations. JSON uses `scripts/provenance.py`. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for the two live directories.

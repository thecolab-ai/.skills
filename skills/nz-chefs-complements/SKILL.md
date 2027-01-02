---
name: nz-chefs-complements
description: "Search Chef's Complements New Zealand kitchenware for current and struck-out GST-inclusive NZD prices, specials and online stock by page. No delivery estimates or branch inventory."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Chef's Complements"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.chefscomplements.co.nz/wp-json/wc/store/v1/products"
  thecolab.allowed_domains: "www.chefscomplements.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Chef's Complements NZ

Search the [kitchenware catalogue](https://www.chefscomplements.co.nz/)
by product or brand. Run from this skill directory.

```bash
python3 scripts/cli.py "Peugeot Lalique"
python3 scripts/cli.py knife --sale --json
python3 scripts/cli.py ladle --page 2
```

- Searches fold accents, curly apostrophes and dashes for the catalogue.
  The store distinguishes `chef's` from `chefs` and `non-stick` from
  `non stick`. An empty page applies only to the spelling in `source_url`.
- A request returns one page of up to five products. Use `next_page`
  with the same keyword and filters until null. `paging_complete` marks
  the last page. Listings and totals can change between requests.
  Missing SKUs stay unknown. If `partial` is true, report `skipped_count`
  and the names or positions in `skipped`. Totals include those items.
  Truncation or a nonempty page without verifiable rows fails the page.
- Quote the displayed NZD price or range including GST. A null price
  means the display could not be verified. Keep struck-out prices
  separate. The store supplies the sale flag and applies `--sale`.
- Give the listing's stock label, keeping backorders separate from
  in-stock items. Products with options can have different prices or
  stock by size and colour. `attributes` gives published names and values
  such as materials, capacity and colours. A null `attributes` value means
  these details could not be verified. `has_variations` is the store's
  flag for each attribute. These values do not establish which combinations
  are in stock. No branch availability or delivery quotes.
- Cite Chef's Complements, link to the specific product and give the
  UTC retrieval time. The catalogue modification time is feed-wide.
  Product update times, promotion periods and freshness are unknown.
- A verified empty first page succeeds. Out-of-range pages exit 2.
  On refusal or rate
  limit (4), stop and try later. Repeated requests from a cloud server
  and a home connection both hit this limit in testing. Network failures
  exit 5 and inconsistent data exits 6.

The [terms](https://www.chefscomplements.co.nz/terms-conditions/) restrict
materials to personal, non-commercial use and prohibit reuse on another
website. Excerpts and links require clear credit and a direct link to
the original. No open data licence. MIT applies to the code only.

See [source notes](references/source-notes.md).

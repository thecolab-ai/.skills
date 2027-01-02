---
name: nz-shoe-science
description: "Search Shoe Science New Zealand for running and walking shoes by model. Read published width and terrain, US sizes, NZD prices and online availability. No branch stock, quantities or fitting advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Shoe Science"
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
  thecolab.source_url: "https://www.shoescience.co.nz/"
  thecolab.allowed_domains: "www.shoescience.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Shoe Science NZ

Run from this directory. Search the [shop](https://www.shoescience.co.nz/)
for a model, then use a product handle to see the shoe's size selector.

```bash
python3 scripts/cli.py search "GEL Trabuco 14"
python3 scripts/cli.py search trail --page 2 --json
python3 scripts/cli.py sizes gel-trabuco-14-women-b-green
python3 scripts/cli.py sizes 1080-15-women-d-wider --json
```

- Search normalises macrons, quotes and dashes before sending keywords.
  Add `--literal` to keep the original spelling and punctuation. This can change the results.
  Use the same setting for subsequent pages. The shop can include related products
  and accessories. Report card prices as starting prices when `price_from` is true. Use `sizes` to verify variant prices. Quote the title and any width and terrain labels, stack offset and weight where supplied. Leave
  absent labels unknown. A keyword like “trail” can return road shoes.
- Search reads one page. Give the page, total, next page and any skipped
  records. Follow `next_page` until null for more. A complete search in
  a single response has `paging_complete` true.
- `sizes` supports shoes with one US size selector. Include the shoe name,
  listed US size, NZD price and online availability with the variant link.
  Omitted sizes are unknown. An enabled option does not confirm inventory
  or pickup at a shop. Never infer fit or convert sizes.
- Cite the source URL and UTC retrieval time. The page publication date
  includes its source offset when given. Stock and price dates are unknown.
  Report partial data in either mode, including any skipped entries.
- Verified zero matches exit 0. Invalid input or an out-of-range page exits 2, access limits 4, connection problems
  5 and unsupported or unverifiable data 6.

© Shoe Science. The [terms page](https://www.shoescience.co.nz/policies/terms-of-service)
shows a heading without reuse terms. No open licence identified. MIT applies
to the code only. See [source notes](references/source-notes.md).

---
name: au-harris-farm
description: "Search Australian Harris Farm Markets groceries for online prices in AUD by store, product name and pack size. Use for listed location prices, not shelf prices, stock or checkout."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Harris Farm Markets"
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
  thecolab.source_url: "https://www.harrisfarm.com.au/search"
  thecolab.allowed_domains: "www.harrisfarm.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Harris Farm Markets online prices

Use Python 3.10+ and the repository's shared lib/nzfetch.py. No key or login.
Use the exact location name (case insensitive) or ID from the search site's
location list. The list includes online and specialist entries and may differ
from a physical store directory.

```bash
python3 skills/au-harris-farm/scripts/cli.py stores --json
python3 skills/au-harris-farm/scripts/cli.py search banana --store Manly --json
python3 skills/au-harris-farm/scripts/cli.py search 4211 --store "West End"
```

Search by keyword or SKU. Verify the returned name and SKU because the
site also returns related items. Follow `meta.next_page` with `--page N`
until null to read further pages. Each request fetches one page (up to 50).
`total` counts all search hits before any location selection. `partial`
is true whenever a single response covers only part of that search.
Results can change between requests.

- Quote the location with each online price. `price_aud` is the store's
  product price from the card's location map, in Australian dollars. Use
  the pack or weight as named. A missing or zero price is unknown (null).
  The default browse price can belong to a different store.
- Check `listed_available` alongside the price. True means the location
  occurs in the site's availability list, false means absent, null means
  the list was unavailable. A price can exist in all three cases. Never
  infer stock, eligibility, shelf price or final cost from a listing.
- The [search page](https://www.harrisfarm.com.au/search) gives no price
  date or validity period. `data_date` is null. `retrieved_at` is UTC
  retrieval time only. Include the source URL and retrieval time.
- Unknown store, no matches or invalid page returns exit 2. Blocks (including
  429), network failures and changed markup return 4, 5 and 6 respectively.

[Harris Farm Markets terms](https://www.harrisfarm.com.au/pages/terms-conditions)
limit content to general information and use, prohibit reproduction, and
warn that online and in-store prices can differ. No open licence is stated.
The fixture uses the site's trimmed field structure with synthetic products
and locations. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py`
for one live search.

See [source notes](references/source-notes.md) for field mapping and checks.

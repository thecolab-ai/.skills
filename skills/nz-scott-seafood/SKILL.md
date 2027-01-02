---
name: nz-scott-seafood
description: "Check Scott Seafood New Zealand online fish, crayfish and shellfish prices by pack size or option, plus availability flags and holiday notices. Excludes delivery costs and in-store stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Scott Seafood"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://scottseafood-orders.co.nz/collections/fresh-products"
  thecolab.allowed_domains: "scottseafood-orders.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Scott Seafood NZ pack prices

Run from the skill folder. No authentication required.

```bash
python3 scripts/cli.py fresh --search "Snapper Fillets" --json
python3 scripts/cli.py frozen-whole --search Whitebait
python3 scripts/cli.py frozen-shellfish --search "Tasmanian Scallops"
python3 scripts/cli.py frozen-fillets --search Trevally
```

Choose one collection. Search title or option text with `--search` (for example `"snapper 250g–300g"`).
You can combine product and pack keywords. Add `--title-only` for the original title substring search.
This can match “50g” inside “250g”, so check the printed weight. Filter online options with `--stock in` or `--stock out`,
or omit filters to list all packs. A filter with no match in a populated collection gives an error. Read the actual
title and option for weight and condition. The shop sometimes lists fresh
products in frozen collections. Pack sizes can differ from URL wording.

Prices are NZD per listed option. The optional `compare_at_price_nzd` is a feed reference price and can even be lower than the selling price. Do not infer savings. Stock is a website flag only. If store
and feed stock counts disagree, availability is unknown and stock filters
fail. Include the holiday notice when present. No checkout, freight, pickup
guarantee, counter stock or order placement.

Report partial results and skipped entries. JSON gives product links, optional option labels, feed timestamps with
source UTC offset, matching and listed variant counts, collection size and
UTC retrieval time. Feed timestamps can be request times, so `latest_data` is null.
The site gives no separate effective date for prices.

[Scott Seafood terms](https://scottseafood-orders.co.nz/policies/terms-of-service)
subject visits and privacy disputes to its notice and conditions of use,
including arbitration, limitations on damages and New Zealand law.
No catalogue reuse licence identified. Credit and link to Scott Seafood.
MIT applies to code. See [source notes](references/source-notes.md).

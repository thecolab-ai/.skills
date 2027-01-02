---
name: au-wiselist-basket
description: "Compare Woolworths, Coles and ALDI grocery prices in seven Australian cities using the latest monthly WiseList Basket Test. Includes 34-item totals, pack sizes, conversions and carried prices. No live quotes or shopping advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "WiseList Pty Ltd"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.wiselist.app/how-we-measure/"
  thecolab.allowed_domains: "www.wiselist.app"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# Australian supermarket basket prices

Read one city from [The WiseList Basket Test, wiselist.app](https://www.wiselist.app/how-we-measure/). Run from this directory.

```sh
python3 scripts/cli.py Sydney bananas
python3 scripts/cli.py Melbourne mince --json
python3 scripts/cli.py Darwin milk
```

Choose Sydney, Melbourne, Brisbane, Adelaide, Perth, Hobart or Darwin. The optional second argument matches a basket name fragment or whole words in any order. If no item matches, try product names, then item words with specification terms such as “toilet roll”. Check `matched_by`. A product match includes other chains’ equivalents for comparison. Omit it for all lines. Hobart and Darwin cover Woolworths and Coles. Other cities also cover ALDI. No Canberra sample.

- Lead with the **week of** `latest_data` and the city. This monthly test samples one pricing location per chain. Report `pricing_locations` as WiseList describes them, including pricing zones. Dates are Australian calendar labels. Retrieval is UTC.
- Give the item specification, product and pack. `shelf_price` is the published shelf figure in AUD. `unit_price` preserves the stated basis when available. `line_price` is the AUD figure used for the test quantity. The latter can differ from the cost of a purchasable pack.
- Include flags and notes. `on_special` can include a membership offer. `converted` flags a quantity conversion. `carried` uses another week and `other_capitals` signals a price drawn from other cities. Blank fields are unknown.
- `full_basket_totals` covers the entire published basket even with a filter. `split_by_store_total` is WiseList’s published two-store total in AUD for the same full basket when verified. Report partial warnings and identify skipped rows. Counts are item–chain lines from one city CSV. No split shopping plans, retailer endorsements, local stock or current checkout quotes.

Unknown city, empty query or no match exits 2, blocked access 4, network failure 5, future or inconsistent report or a miss with skipped item lines 6. An unverified split summary alone leaves the item search intact.

Credit and link [The WiseList Basket Test, wiselist.app](https://www.wiselist.app/how-we-measure/). The page explicitly licenses the basket, rules, figures and per-item CSVs under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), including commercial reuse. Data here is filtered and reformatted. The wider platform has [separate personal-use terms](https://www.wiselist.app/terms-and-conditions/). See [source notes](references/source-notes.md).

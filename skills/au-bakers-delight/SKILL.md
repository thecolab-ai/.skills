---
name: au-bakers-delight
description: "Look up Bakers Delight Australia breads and snacks by product name and read serving sizes and nutrition per serve and per 100g. No bakery-specific prices, stock, allergens or dietary advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Bakers Delight"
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
  thecolab.source_url: "https://www.bakersdelight.com.au/collections/all-products"
  thecolab.allowed_domains: "www.bakersdelight.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bakers Delight Australia nutrition

Find product pages from this directory. Copy an exact `slug` into the nutrition command.

```sh
python3 scripts/cli.py search "cheese bacon" --json
python3 scripts/cli.py nutrition cheese-bacon-roll
python3 scripts/cli.py nutrition wholemeal-flour-loaf --json
```

Search checks every product in the Australian sitemap for all query fragments in the image title or URL slug. A leading Bakers Delight is optional and “and” matches an ampersand. Counts refer to listed pages. The source's `page_modified` timestamps include offsets and may simply track sitemap generation. They cannot date a recipe. Check the actual product title and serving basis on the nutrition result.

Report the full serving size, servings per pack and the column used. The panel gives averages per serving and per 100g for energy (kJ), protein, total and saturated fat, carbohydrate, sugars and dietary fibre (g) and sodium (mg). Read `additional_nutrients` for extra fats, omega-3 ALA and supported minerals and vitamins. Preserve any RDI annotations. The daily intake column is excluded.

Check `meta.partial`. Report the count and names in `meta.skipped` for unreadable listings or nutrient rows. Never infer a zero value for an entry in `omitted_nutrients`. Ingredients can vary and the nutrition panel has no effective date. Retrieval is UTC.

Some listings lack a standard panel. Do not infer price, local stock, allergen safety or dietary suitability. No ordering or bakery selection.

[Bakers Delight terms](https://www.bakersdelight.com.au/pages/terms-and-conditions) section 4 reserves intellectual property rights to Bakers Delight Holdings or its licensors and makes the material available for information only. No commercial reuse grant identified. Attribute the product page and use factual values. See [source notes](references/source-notes.md).

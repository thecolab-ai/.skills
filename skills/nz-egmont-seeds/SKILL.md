---
name: nz-egmont-seeds
description: "Search Egmont Seeds New Zealand by variety or SKU. Look up packet labels, sowing seasons, germination temperature and time, and days to harvest or flowering as printed. No planting advice or stock checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Egmont Seeds"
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
  thecolab.source_url: "https://egmontseeds.co.nz/search"
  thecolab.allowed_domains: "egmontseeds.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Egmont Seeds NZ

Run in this directory. Use a keyword or SKU to find product handles.
Copy a returned handle exactly, as some differ from the variety name.

```bash
python3 scripts/cli.py search 63580
python3 scripts/cli.py search tomato --page 2 --json
python3 scripts/cli.py product beans-broad-imperial-green
python3 scripts/cli.py product tomato-grape-sweet-hearts-f1-hybrid --json
```

- Search folds accents, removes quotes and treats dashes as spaces
  except in codes like `CF-123`. Use `search Māori --literal` to preserve
  accents and punctuation. This can change the ranking and total. Keep
  the same mode when paging and check the query in the source URL.
  Search follows Egmont's ranking and can return loosely related products.
  Check names before quoting. Report the advertised total, returned count,
  and skipped positions or growing labels. Some positions have no public product card.
  Cards can include a SKU, a packet label and growing labels. A card
  describes one listing. Use `product` for the displayed botanical name,
  SKU and full packet options.
  Follow `next_page` until null. `paging_complete` indicates the last page,
  even if some results were missing. Report partial pages explicitly.
- Quote `size_labels` as printed options. These may include disabled sizes.
  Preserve the site's growing labels, seasons and units. Treat missing
  fields as unknown. Report any `reversed_day_ranges` as source anomalies,
  with the original wording. Do not infer planting dates or correct values.
  No stock, pricing, cultivation advice or germination guarantee.
- Include the source URL and UTC retrieval time. No update date is given.
  Invalid input and pages beyond the results exit 2, access refusals 4, network failures 5
  and unverified pages 6.

© Egmont Seeds. All rights reserved. The [terms of service](https://egmontseeds.co.nz/policies/terms-of-service)
cover purchasing and delivery. No open licence identified. MIT applies to
code. See the [source notes](references/source-notes.md).

---
name: au-lighting-illusions
description: "Read Australian Lighting Illusions fan and light prices, dimensions, fittings and performance specs by product URL. Excludes stock and installation advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Lighting Illusions"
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
  thecolab.source_url: "https://www.lightingillusions.com.au/product/"
  thecolab.allowed_domains: "www.lightingillusions.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Lighting Illusions Australia

Supply one exact product link or its final slug from [Lighting Illusions](https://www.lightingillusions.com.au/). A trailing slash is optional. Select the colour and size first and confirm the model in the result.

```bash
python3 skills/au-lighting-illusions/scripts/cli.py calibo-smart-cloudfan-48-1220mm-abs-energy-efficient-dc-ceiling-fan-and-remote-white-cft-348w-wh-23371
python3 skills/au-lighting-illusions/scripts/cli.py calibo-bower-1-light-alabaster-stone-pendant-brass-bow-1pn-e27-br-31245 --json
python3 skills/au-lighting-illusions/scripts/cli.py https://www.lightingillusions.com.au/product/mercator-domino-3-in-1-bathroom-heater-exhaust-fan-dual-led-light-white-bh152eswwh-23113
```

Read `meta` for the SKU, model, name, advertised AUD price, source link, UTC retrieval time and row counts. Brand and GTIN-13 are included when published. The page has no as-of date (`latest_data` is null). Each result keeps the section, label, value and any source units. This covers the three published specification tables for one option, without pagination. Counts cover readable rows. When `partial` is true, report `skipped_count` and the field names or positions in `skipped`. Other options, marketing features, stock, installation requirements and shipping are outside scope.

Exit 2 for invalid input, HTTP 404 or a complete Not Found page, 4 for blocks or rate limits, 5 for fetch failures and 6 for an incomplete or inconsistent listing.

The [site footer](https://www.lightingillusions.com.au/) claims copyright Lighting Illusions. Its [Terms & Conditions](https://www.lightingillusions.com.au/terms-and-conditions) link returned HTTP 404 when checked. No open licence or commercial reuse permission verified. Check permission for your use.
See [source notes](references/source-notes.md).

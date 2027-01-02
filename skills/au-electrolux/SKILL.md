---
name: au-electrolux
description: "Look up Electrolux Australia Compatible Products model lists by accessory page URL for laundry kits, vacuum filters and other parts. Personal use only. No fit verdicts or prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Electrolux Australia"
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
  thecolab.source_url: "https://www.electrolux.com.au/"
  thecolab.allowed_domains: "www.electrolux.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Electrolux Australia accessory model lists

Use for personal non-commercial lookups only. Give the accessory product URL or its path from [Electrolux Australia](https://www.electrolux.com.au/). Supports laundry, fridge and freezer, dishwasher, cooking, air care and vacuum accessories with a Compatible Products table. Excludes ownership support pages.

```bash
python3 skills/au-electrolux/scripts/cli.py laundry/accessories/sta9gw3/ --model EDH903R7WC
python3 skills/au-electrolux/scripts/cli.py vacuum-cleaners/accessories-and-consumables/ef144a/ --json
python3 skills/au-electrolux/scripts/cli.py https://www.electrolux.com.au/fridges-and-freezers/accessories/etk7080/ --model ETE5407SA-L
```

Read the full table or supply one exact appliance code with `--model` (case insensitive). Keep suffixes and repeated hyphens. Enclosing quotes, macrons and dash variants are accepted for model matching. Paths can start with a slash. Each row gives the published code, name and appliance link. Cite the accessory URL and UTC retrieval time. No as-of date is published for the list (`latest_data` is null). The table has no pagination. `meta.total` counts all listed models before filtering.

If `meta.partial` is true, report `skipped_count` and `issues` with the verified rows. An unmatched model on a partial list is unverifiable (exit 6). Only the explicit table is read. An omission does not establish incompatibility. Two appliances listed for the same stacking kit are not necessarily a compatible pair. No fit or installation advice.

Exit 2 for invalid input, 404 or model absent from a verified list, 4 for blocks or rate limits, 5 for fetch failures and 6 for missing or inconsistent tables. Treat all errors as unknown compatibility.

[Electrolux terms and conditions](https://www.electrolux.com.au/terms-and-conditions/) allow personal non-commercial access and downloads only. Retain all copyright and proprietary notices. Restrictions include copying and modification, public or commercial use and transfer without notice and acceptance of the obligations. No redistribution rights assumed.
See [source notes](references/source-notes.md).

A panel without model rows is unverified and exits 6. An absent model on a complete populated list still exits 2.

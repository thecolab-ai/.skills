---
name: au-smarthome
description: "Check Australian SmartHome product prices and advertised stock by URL, including device colour, size and model options. No installation advice, stock guarantees or checkout totals."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "SmartHome Australia"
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
  thecolab.source_url: "https://www.smarthome.com.au/product/"
  thecolab.allowed_domains: "www.smarthome.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# SmartHome Australia prices and option stock messages

Pass an exact product link or slug from [SmartHome Australia](https://www.smarthome.com.au/). Remove query parameters first. This reads a single public listing.

```bash
python3 skills/au-smarthome/scripts/cli.py home-assistant-green
python3 skills/au-smarthome/scripts/cli.py https://www.smarthome.com.au/product/smarthome-zigbee-smart-plug-with-energy-metering/
python3 skills/au-smarthome/scripts/cli.py smarthome-wall-tablet-android-14-control-panel-10-1-or-15-6 --json
python3 skills/au-smarthome/scripts/cli.py simplidock-wall-mount-for-ipad
```

Read `meta.product_type` before quoting prices in AUD. A bundle row gives the advertised starting price. Quote separately listed components from `meta.bundle_items` individually. Their stock messages do not establish availability of the configured bundle. Simple products return the advertised price and a crossed-out price where shown. Variable products return one row per published option with its SKU, option labels, display and regular prices and reported stock text. A null option stock message means the page supplies no text. Keep the option’s `is_in_stock` flag distinct from its stock message. The store’s in-stock flag can still conflict with the parent offer. Keep option values together. The count covers only the rows embedded in this page. Other combinations are unknown. Report `meta.skipped_count` and `meta.skipped` for partial listings. No pagination.

Cite the product URL and UTC retrieval time. No update date (`latest_data` is null). A parent offer can have a price validity end date, checked against Australia/Sydney time including daylight saving. This does not date the stock. Report parent metadata and option messages separately. Flag `stock_discrepancy` and treat availability as unknown when they disagree. Backorders and unsupported layouts can fail closed. No delivery, order or installation checks.

Exit 2 for invalid input or 404, 4 for blocks or rate limits, 5 for fetch failures and 6 for unverifiable, expired or changed data.

The [help centre](https://www.smarthome.com.au/help-support/) links to a [privacy policy](https://www.smarthome.com.au/support/smarthome-privacy-policy/). No separate site-use terms or open licence identified. Check permission for your use, including commercial reuse.
See [source notes](references/source-notes.md).

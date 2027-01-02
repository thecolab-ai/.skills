---
name: nz-itm-stratford
description: "Search ITM Stratford’s New Zealand online store by product name or SKU for building supplies, timber, insulation, hardware and tools. Returns GST-inclusive NZD prices, units and listed stock or backorder flags for the Stratford store in Taranaki only. No national ITM stock, trade pricing, freight quotes or orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "taranaki"
  thecolab.place: "stratford"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "ITM Stratford"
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
  thecolab.source_url: "https://www.itmstratford.co.nz/"
  thecolab.allowed_domains: "www.itmstratford.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ITM Stratford building supplies

Look up [ITM Stratford](https://www.itmstratford.co.nz/) online listings for Taranaki. These prices and stock flags apply only to this store.

```bash
python3 skills/nz-itm-stratford/scripts/cli.py search "Pink Batts" --json
python3 skills/nz-itm-stratford/scripts/cli.py search decking --page 2 --json
python3 skills/nz-itm-stratford/scripts/cli.py sku 7113170 --json
```

- Search tries the original wording first. A zero count can trigger one retry with accents, quotes, dashes and sizes such as 90×45 normalised. Check `meta.search_term` for the wording used. Follow `meta.next_page` with the same query. Each page contains up to 20 listings ordered by product ID. `total` is the store's count across stock states. `complete` means this response covers all matches. Omit `--json` for text.
- Use `categories` to distinguish materials from accessories. `meta.stock_status_counts` counts listings across all pages by stock status. Inventory quantities are separate.
- Give the product link, SKU when shown, exact sales unit and NZD price including GST. The [store terms](https://www.itmstratford.co.nz/terms-conditions/) describe local delivery, a separate fuel adjustment surcharge and final pricing at checkout. Prices exclude checkout extras. Do not calculate totals.
- Report `meta.skipped` and `meta.skipped_names` when listings could not be verified. Preserve the store's stock wording and backorder flag. Some items require ordering from suppliers. The flags cannot confirm physical availability or delivery.
- Report UTC retrieval time. The store gives no stock or price date. For an exact SKU, `latest_data` is the product **page** modification time with its source offset. This may predate a price change.
- The store states no open data licence in its terms. Check reuse rights. Fixtures contain only trimmed factual product fields, price and date markup and totals.

See [source notes](references/source-notes.md) for checks and limitations. Run `scripts/test_contract.py` with Python for offline tests or `scripts/smoke_test.py` for a live search.

A confirmed empty search succeeds (exit 0) with an empty results list. Stock remains unknown.

---
name: au-bathware-direct
description: "Browse the Bathware Direct Australia sale collection page by page. Check sale and regular AUD prices, starting prices and stock or special order labels for bathroom products. No full catalogue search, variant quotes or delivery estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Bathware Direct"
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
  thecolab.source_url: "https://www.bathwaredirect.com.au/collections/sale"
  thecolab.allowed_domains: "www.bathwaredirect.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bathware Direct Australia

Use the [sale collection](https://www.bathwaredirect.com.au/collections/sale)
for current sale listings, including accessories, taps and fittings.

```bash
python3 skills/au-bathware-direct/scripts/cli.py
python3 skills/au-bathware-direct/scripts/cli.py --page 2 --json
```

- Start at page 1. Request page 2 only if `next_page` is 2. Continue with
  the returned page numbers until `paging_finished` is true. Give the
  page, returned count and collection total. Check for duplicate links
  or changed totals across requests. Only `all_results_returned` means
  a single response covers the whole collection.
- Quote both AUD prices with the brand, title, stock label and product URL.
  When `from_price` is true, prefix the sale price with **from**. Options
  can cost more. The regular price is the displayed comparison amount.
  Quote `saving_label` as printed when present. It is the retailer’s badge.
  Special Order and low-stock labels apply to the listing. Variant or
  branch availability, delivery dates and checkout prices are unknown.
- Include the source URL and UTC retrieval time. No price update date
  or verified sale end date is given. Invalid input or HTTP 404 exits 2,
  blocking or rate limits 4, network failure 5 and unverifiable pages 6.

[Bathware Direct terms](https://www.bathwaredirect.com.au/policies/terms-of-service)
state that prices include GST, exclude delivery and may change. No open
data licence identified. See [source notes](references/source-notes.md).

Report the count, positions and available names of skipped cards on a partial page. The source total includes those cards.

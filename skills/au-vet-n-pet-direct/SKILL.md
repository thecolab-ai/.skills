---
name: au-vet-n-pet-direct
description: "Find Australian vet-n-pet DIRECT supplies and compare listed one-time and Auto-ship prices by pack size and delivery frequency. Online availability only. No veterinary advice, ordering or subscriptions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "vet-n-pet DIRECT"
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
  thecolab.source_url: "https://www.vetnpetdirect.com.au/"
  thecolab.allowed_domains: "www.vetnpetdirect.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# vet-n-pet DIRECT Australia

Use this for individual shopping lookups on [vet-n-pet DIRECT](https://www.vetnpetdirect.com.au/).

```bash
python3 scripts/cli.py search "hypro ocean"
python3 scripts/cli.py product hypro-ocean-fish --json
python3 scripts/cli.py product prime100-spd-air-dried-kangaroo-pumpkin --code P100KP600
python3 scripts/cli.py product kongr
```

Search returns up to five suggested products with handles. This is a partial list without a total, date or next page. Check the title and use the exact handle for pack details. Optional `--code` matches the exact SKU or barcode in that product, including leading zeroes.

Suggestions can include related products. The search availability flag is for the product as a whole. Check the specific pack before quoting availability. Report `skipped_count` and the names in `skipped` for incomplete results.

- Prices are AUD for the specified variant. Keep one-time prices separate from recurring prices per delivery. Each Auto-ship price lists the delivery intervals that share it. Empty `autoship` means no plan listed. [Auto-ship terms](https://www.vetnpetdirect.com.au/pages/auto-ship-set-forget) explain why later orders may cost more or less.
- If supplied, `compare_at_aud` is the store's comparison price. It gives no date or price history.
- Report availability as the online storefront flag. A listing cannot confirm quantity, shipping, eligibility, delivery timing or checkout price. No veterinary advice, account access, ordering or plan changes.
- Product and variant dates are unknown because feed timestamps can reflect page refreshes. Stock and plan update times are unknown. Retrieval is UTC. Product totals are for this product and filter only.
- The [terms](https://www.vetnpetdirect.com.au/pages/terms-conditions) restrict use to shopping or ordering on the site. Copyright is reserved. Copying, modifying and distributing materials require prior written permission. No commercial reuse rights are granted. Use only for shopping and do not republish content.

See [source notes](references/source-notes.md) for checks and limitations.

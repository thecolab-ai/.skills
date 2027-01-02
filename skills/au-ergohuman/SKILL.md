---
name: au-ergohuman
description: "Look up Ergohuman Australia office and gaming chair listings, sale and original AUD prices, out-of-stock labels, SKUs and published dimensions, including seat height by wheel type where stated. No postcode stock checks, fit advice, option pricing or purchases."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Ergohuman Australia"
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
  thecolab.source_url: "https://www.ergohuman.com.au/ergohuman-2-ultra-office-chair/"
  thecolab.allowed_domains: "www.ergohuman.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ergohuman Australia

List one chair range (`ultra`, `gaming`, `elite` or `luxury`). Copy a slug
from that range for the SKU and the published dimensions, including any
distinctions by wheel type. Keep the labels beside their values.
Range and slug matching ignores case, accents and quotes. Spaces and
dashes are interchangeable in the slug.

```bash
python3 skills/au-ergohuman/scripts/cli.py ultra
python3 skills/au-ergohuman/scripts/cli.py ultra ergohuman-ultra-mesh --json
python3 skills/au-ergohuman/scripts/cli.py gaming ergohuman-ultra-gaming-chair-aurora-white-legrest
```

Prices in AUD include GST. Report `original_price_aud` beside `price_aud`
when a sale shows both. Preserve the range card's `stock_label` if present.
A missing badge says nothing about availability. Postcode stock, freight,
upgrades and option prices are unknown. Do not infer fit or safety.
Measurements retain source units such as cm and kg. This covers the four
named ranges only. No postcode entry, cart, checkout or account access.

With `--json`, read `results` with `meta`. The range total covers all cards
before filtering. Check `partial`, one-based `skipped_positions`, matching `skipped_names` and
`missing` (unknown fields). Each range must fit on one page. Report
`latest_data` as the page revision with its original UTC offset and
`retrieved_at` as UTC. Price effective date and refresh schedule are unknown.
An old page revision may mean stale data.

[Terms and conditions](https://www.ergohuman.com.au/ergohuman-terms-conditions/)
of Vine Trail Pty Ltd trading as Ergohuman Australia prohibit copying,
publishing, distributing or reproducing site content for business or
commercial purposes. Respect these restrictions. See
[parser and source notes](references/source-notes.md).

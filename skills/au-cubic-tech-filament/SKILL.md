---
name: au-cubic-tech-filament
description: "Check Australian Cubic Technology 3D printing filament prices and online availability by PLA, PETG, ABS or ASA collection, colour, spool label or SKU. No warehouse stock or printer compatibility."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Cubic Technology"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://cubictech.com.au/collections/pla-filament"
  thecolab.allowed_domains: "cubictech.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Cubic Technology Australia filament

Requires Python 3.10+ and network access. Choose a collection with `pla`, `petg`, `abs` or `asa`. From this folder,
use `--search` for a case-insensitive substring in the product name,
variant label or SKU. Without it, the command returns all verified options
in the collection, including unavailable ones.

```bash
python3 scripts/cli.py pla --search PLA0101
python3 scripts/cli.py petg --search clear --json
python3 scripts/cli.py abs --search black
python3 scripts/cli.py asa --json
```

Quote the complete product and option labels with the SKU, AUD price,
online availability flag and variant link. Preserve spool, refill,
diameter and pack distinctions. “Default Title” supplies no extra
option information. A missing SKU is unknown. Do not infer price per
kilogram, filament compatibility, quantity on hand, GST or delivery.

Give the collection URL, UTC retrieval time. All variants can carry the request time, so `updated_at` and
`latest_data` are null. The store gives no price-effective date.
Report `returned` of `verified_variants` and the separate `total_products`.
If `partial`, give `skipped_count` and the product or variant identifiers
and one-based positions in `skipped`. Missing option groups also appear
there. Only collections fitting one 250-product feed page are supported.

The [terms of use](https://cubictech.com.au/pages/terms-of-use) limit
reproduction of website material to what the copyright notice permits.
No open licence identified. Check permission before reusing material.
See [source notes](references/source-notes.md) for checks and exit codes.

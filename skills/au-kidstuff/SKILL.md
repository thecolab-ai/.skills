---
name: au-kidstuff
description: "Look up Kidstuff Australia toys by name, SKU or barcode for AUD prices and web availability. Check an exact product code against listed variants. No age guidance, local store stock or ordering."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Kidstuff"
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
  thecolab.source_url: "https://www.kidstuff.com.au/"
  thecolab.allowed_domains: "www.kidstuff.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Kidstuff Australia

For personal, non-commercial research. Use a toy name, SKU or barcode to find
up to five suggestions on [Kidstuff](https://www.kidstuff.com.au/).

```bash
python3 scripts/cli.py search puzzle --json
python3 scripts/cli.py search 231520KS --json
```

Search can return related products. It has no catalogue total, next page or
update time. Prices are suggested ranges in AUD. A positive availability flag
may apply to only one option. Never infer absence or sold-out status from a
missing suggestion.
If the storefront returns zero suggestions, the tool can retry once with
accents, quotes and dashes normalised. The source URL shows the final query.

Use a returned handle to check the listing. For an exact identifier lookup
pass the original code including leading zeroes, with case preserved.

```bash
python3 scripts/cli.py product bello-australian-animal-puzzle --code 9347631003590 --json
```

- Omit `--code` to see all listed variants. The filter checks only this product.
  `variants_checked` counts verified options and `total` counts matching ones.
- Report the vendor when listed, variant, SKU, barcode if provided, price in AUD, storefront flag
  and product link. Local stock, quantities, pickup and delivery are unknown.
  Never infer age suitability from catalogue tags.
- Give the UTC retrieval time. The storefront can regenerate timestamps on request. Product and price update dates are unknown.
  A mismatch, block or empty search gives no evidence about stock.
- For partial answers report `skipped_count` and the names in `skipped`.
  An unverified option cannot establish a code mismatch.

Omit `--json` for text. See [source notes](references/source-notes.md).
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.

## Terms

[Kidstuff terms](https://www.kidstuff.com.au/policies/terms-of-service)
allow personal, non-commercial research, search and shopping. Viewing and
browsing are permitted. Downloading, reproducing, distributing, transmitting
or otherwise exploiting content requires written permission. Keep lookups
individual and transient. The fixture retains the observed fields with
synthetic values.

A verified empty lookup exits 0. The source and retrieval time remain available even when no records are listed.

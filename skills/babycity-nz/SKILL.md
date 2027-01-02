---
name: babycity-nz
description: "Query babycity NZ's public storefront search, product details, current online price snapshots, variant availability, and verified store-locator page. Use when comparing babycity products, looking up a product handle or URL, or finding official babycity store information. Read-only; no cart, checkout, account, payment, booking, or other mutations. Product pages use canonical /shop/... storefront URLs."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "babycity"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.babycity.co.nz"
  thecolab.allowed_domains: "www.babycity.co.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# babycity NZ

Use this skill for narrow, live lookups against babycity NZ's public storefront.

## Where it works

Checked 22 December 2026 from a New Zealand address, an overseas server and the nightly CI runs.

- From New Zealand and in CI: every command worked.
- From the overseas server: babycity refused every page with HTTP 403 (exit 4). Run it from a New Zealand connection.
- babycity does not publish stock. Search results give `available_online: null`. On a product page, `true` means only that the page has a buy button, `false` that the button is switched off, and `null` that it has none. None of these is a stock level.
- Its [terms](https://www.babycity.co.nz/terms-and-conditions) prohibit reproducing or using site content without written consent.

## Workflow

1. Use `search` to discover products by keyword.
2. Use the returned handle with `product` for variants and exact product detail.
3. Use `stores` to retrieve the verified official store-locator page.
4. Prefer `--json` for comparisons and agent workflows.
5. Cite `source_url` and `retrieved_at`; describe prices as current snapshots.

## CLI

```bash
python3 skills/babycity-nz/scripts/cli.py search "cot" --limit 5 --json
python3 skills/babycity-nz/scripts/cli.py product duet-carrycot-bundle-mountain-buggy-duettm-carrycot-plustm-bundle-11918 --json
python3 skills/babycity-nz/scripts/cli.py stores --json
```

Commands:

- `search <query> [--limit 1..10] [--timeout 1..30] [--json]`
- `product <handle-or-product-url> [--timeout 1..30] [--json]`
- `stores [--timeout 1..30] [--json]`

Network timeout defaults to 10 seconds. Search is bounded to 10 storefront results. Availability never means physical store stock.

## Boundaries

Only public HTTPS GET requests are implemented. Do not use this skill for carts, checkout, accounts, payments, orders, prescriptions, bookings, hire, or mutations. Do not claim historical pricing or physical-store inventory.

## Resources

- CLI: `scripts/cli.py`
- Live outage-tolerant checks: `scripts/smoke_test.py`
- Endpoints and response notes: `references/api-notes.md`

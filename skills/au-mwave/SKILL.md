---
name: au-mwave
description: "Check Mwave Australia PC parts, laptops and peripherals by model or SKU. Find product links, AUD prices and dispatch estimates, distinguishing Mwave warehouse stock from supplier availability. No exhaustive catalogue or delivery tracking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Mwave Australia"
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
  thecolab.source_url: "https://www.mwave.com.au/"
  thecolab.allowed_domains: "www.mwave.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Mwave Australia

Use Python 3.10+ to find suggestions by product name or store SKU, then
pass a returned handle to product to check the exact listing.

```bash
python3 skills/au-mwave/scripts/cli.py search 157948 --limit 1 --json
python3 skills/au-mwave/scripts/cli.py search "RTX 5070" --limit 2
python3 skills/au-mwave/scripts/cli.py product logitech-mx-keys-s-wireless-keyboard-mouse-performance-combo-ac67058
python3 skills/au-mwave/scripts/cli.py product msi-geforce-rtx-5070-gaming-trio-oc-12gb-video-card-ac81857 --json
```

- Search uses store suggestions, default 5 and maximum 10. There is no
  paging or total. Treat these as partial even for an exact SKU. A missing
  suggestion says nothing about whether Mwave sells a part.
- Product reads one single-offer page. Check its displayed SKU and model.
  Report the AUD price and dispatch panel together. Supplier availability
  can involve a wait before the item reaches Mwave. Dispatch estimates
  do not establish an arrival date. Unknown panels give null fields and
  complete=false. No stock quantities, account actions or ordering.
- Both commands accept `--json`. retrieved_at is UTC. latest_data on a
  product is its publication time with source offset when present. The site
  supplies no stock or price observation time. No search data date is given.
- Exit 2 indicates bad input, no suggestions or an unknown handle. Blocked
  requests exit 4, connection failures 5 and incompatible data 6. Observe
  retry_after if supplied.

Mwave's [terms of service](https://www.mwave.com.au/policies/terms-of-service)
disclaim responsibility for third-party crawler errors. Prices and
specifications may change without notice. Mwave Australia reserves all
rights. No open licence is stated. See [source notes](references/source-notes.md).

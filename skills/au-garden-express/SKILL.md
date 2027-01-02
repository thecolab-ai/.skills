---
name: au-garden-express
description: "Check Garden Express Australia plants and bulbs by name. Read AUD prices by pack or pot, pre-order and stock labels, and state shipping exclusions. No growing advice, delivery eligibility or ordering."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Garden Express Australia"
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
  thecolab.source_url: "https://gardenexpress.com.au/"
  thecolab.allowed_domains: "gardenexpress.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Garden Express Australia

Use Python 3.10+ for public nursery listings. Search first and pass the
returned handle to product to check a particular pack or pot.

```bash
python3 skills/au-garden-express/scripts/cli.py search daffodil --limit 2
python3 skills/au-garden-express/scripts/cli.py product daffodil-yellow-trumpet
python3 skills/au-garden-express/scripts/cli.py product daffodil-yellow-trumpet --variant 53828616323256 --json
python3 skills/au-garden-express/scripts/cli.py product lemon-lisbon --json
python3 skills/au-garden-express/scripts/cli.py product wisteria-alba-japanese-white
```

- Search returns up to 5 predictive suggestions by default (limit 1–10).
  Total matches and data date are unknown. There is no next page. A
  missing suggestion does not establish that a plant is unavailable.
  Search folds accents, removes quotes and treats dashes as spaces. Use
  `search "Lemon–Lisbon" --literal` to preserve the original spelling and
  punctuation, which can change the shop's suggestions. Optional
  price_min and price_max have no currency label. Confirm AUD prices with product.
- Product checks each option against the storefront's variant list. Quote
  the AUD price for that SKU, including the pack size and stock label.
  Include supplied_as when present. The generic Sold Out selector_label may
  mean Out of Season. For a disabled
  option outside the selected stock panel, stock_label stays null and
  complete=false. Run product again with `--variant` and that row's variant_id
  to read its own stock panel. This returns only that option. The total
  still covers all options.
  Pre-Order can appear even when the structured offer says InStock.
- blocked_states lists product-level state exclusions. An empty list
  leaves delivery unconfirmed. Carrier, postcode, treatment and seasonal
  limits can still apply. See [delivery information](https://gardenexpress.com.au/pages/delivery).
  Null stock, option or restriction fields mean unknown, with complete=false.
- Both commands accept `--json`. retrieved_at is UTC. Product update times are unknown.
  Report skipped_count and skipped if any suggestions or options could not be verified.
- Empty suggestions exit 0. Missing handles and input errors exit 2. Blocked requests
  exit 4, network failures 5 and incompatible data 6. Observe retry_after.

[Garden Express terms](https://gardenexpress.com.au/policies/terms-of-service)
describe purchase and return conditions and treat plant information
and images as a general guide. No open data licence is stated. Read-only
public listings only. See [source notes](references/source-notes.md).

The feed’s updated_at follows request time, so product and stock update dates are unknown.

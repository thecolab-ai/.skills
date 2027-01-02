---
name: au-kitchenaid
description: "Search KitchenAid Australia for appliance models and look up advertised AUD prices and online availability by colour or SKU. Excludes delivery, local stock and checkout discounts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "KitchenAid Australia"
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
  thecolab.source_url: "https://kitchenaid.com.au/"
  thecolab.allowed_domains: "kitchenaid.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# KitchenAid Australia

Find a [KitchenAid Australia](https://kitchenaid.com.au/) appliance by name,
then look up the options on one listing by handle or product URL.
Pass a returned URL ending in `?variant=ID` to select that exact colour.
Other URL parameters are rejected.

```bash
python3 scripts/cli.py search kettle
python3 scripts/cli.py product ksm195-stand-mixer --find "Almond Cream" --json
python3 scripts/cli.py product 1-7l-variable-temperature-electric-kettle-kek1701
```

Search returns up to ten predictive suggestions. Always report that it is
partial with unknown catalogue total. Product checks the listed variants
against the page offers. Optional `--find` matches a substring of the
option name or SKU within the selection. Both ignore case, accents and
quotes. Search keeps ordinary hyphens because they affect store rankings.
Other dashes become spaces. Use `search "tilt–head mixer" --literal` to
send the trimmed phrase unchanged. `--find` treats all dashes as spaces
and also checks literal SKU substrings. All commands support `--json`.

Report the variant URL, SKU, option, AUD price, listed online availability
and UTC retrieval time. When present, `compare_at_price_aud` is the store's
higher comparison price. It does not establish a previous selling price.
Include counts, partial flag, skipped names and positions and unmatched
offers. Complete means both lists on one product agree.
Neither prices nor stock have an update time. Product publication is
separate. Price validity is a source date, checked through that day in
Australia/Sydney (assumed). Prices include applicable GST per
[sale terms §3.2](https://kitchenaid.com.au/policies/terms-of-service).
No guarantee of checkout price, store inventory or delivery. No purchases.

No suggestions exits 0. Exit 2 means invalid input, no option match or missing product, 4 blocked,
5 upstream unavailable, 6 unverifiable data. Treat failures as unknown.

[Website terms](https://kitchenaid.com.au/pages/website-terms-of-use)
permit downloading or printing one copy for personal, non-commercial use
with material and notices intact. Commercial copying or transmission
requires express written permission from KitchenAid Australia Pty Ltd or
Whirlpool Corporation. No open licence. See [source notes](references/source-notes.md).

The store’s robots.txt excludes backorder paths, which the reader rejects.

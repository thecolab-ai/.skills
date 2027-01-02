---
name: au-mtb-direct
description: "Search MTB Direct Australia for mountain bike parts, tyres, helmets and clothing, then check a product handle for SKU, AUD price and online availability. Suggestions only. No fit, in-store stock, freight or purchases."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "MTB Direct Australia"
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
  thecolab.source_url: "https://www.mtbdirect.com.au/"
  thecolab.allowed_domains: "www.mtbdirect.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# MTB Direct Australia

Use Python 3 to find [MTB Direct](https://www.mtbdirect.com.au/) products
and check offers for a handle or clean product URL without query parameters.

```bash
python3 scripts/cli.py search deore
python3 scripts/cli.py product dert-shimano-deore-disc-pads
python3 scripts/cli.py product dert-shimano-deore-disc-pads-sintered --json
```

Search returns up to ten predictive suggestions with handles and links.
It normalises accents, quotes and dash styles while keeping apostrophes,
inch marks and model-number hyphens. Use `search "Dēore" --literal` to send
the original spelling and punctuation. This can change the suggestions.
When listed, `vendor`, `price_min_aud`, `price_max_aud` and
`available` describe the suggestion. Null means unknown. Zero or inconsistent
price ranges are withheld. Search is always partial. A miss does not
establish that the store lacks an item.
Check a specific product for SKU, price in AUD and listed online availability.
Use `options` for the published labels and values, such as diameter and
width. An empty object means the labels could not be established.
A product can be one configuration. If the canonical link differs it can
lead to a family page with other options. Only offers on the requested
page are returned. A family name alone does not identify a size or compound.

All commands support `--json`. Cite the URL and UTC retrieval time.
Prices and availability have no update timestamp. Give the listed and
returned counts, partial flag, any skipped positions and row issues.
A complete page covers the embedded offers only. Never infer warehouse
stock, shipping time, bike fit or a guaranteed checkout price. No cart,
account, purchase or booking actions.

Exit 2 means invalid input or product missing, 4 blocked,
5 upstream unavailable, 6 unverifiable page. Report failures as unknown.

[Website terms](https://www.mtbdirect.com.au/pages/website-terms-of-use)
describe general information use, retained content rights and possible
pricing errors. No open licence or express commercial reuse grant found.
The [FAQ](https://www.mtbdirect.com.au/pages/faq) states prices are Australian
dollars. See [source notes](references/source-notes.md).

An empty suggestion list succeeds (exit 0). It leaves catalogue coverage unknown.

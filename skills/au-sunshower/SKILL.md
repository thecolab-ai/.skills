---
name: au-sunshower
description: "Read Australian SunshowerOnline irrigation prices, SKU and stock messages by fitting size, pack or coil from a multi-option product page. No checkout or installation advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "SunshowerOnline"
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
  thecolab.source_url: "https://sunshoweronline.com.au/"
  thecolab.allowed_domains: "sunshoweronline.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# SunshowerOnline irrigation prices

Use an exact multi-option page from [SunshowerOnline](https://sunshoweronline.com.au/) or its slug. Omit query parameters to return every listed option. Single-item pages and category pages are outside scope. Allow at least one second between requests per [robots.txt](https://sunshoweronline.com.au/robots.txt).

```bash
python3 skills/au-sunshower/scripts/cli.py netafim-low-density-poly-pipe
python3 skills/au-sunshower/scripts/cli.py antelco-poly-ratchet-clamps --json
python3 skills/au-sunshower/scripts/cli.py https://sunshoweronline.com.au/antelco-poly-tees/
```

Read each SKU with its own title, size and pack or coil quantity. A family title may differ from the brand on a particular option. Each AUD amount is for the option as listed. Keep crossed-out prices separate. The displayed price is checked against the selector. Flag `metadata_price_differs` when the product's structured offer differs. The reason and tax basis are unconfirmed. Keep the availability text including any lead time. No inference about exact inventory or delivery.

Cite the product URL and UTC retrieval time. The page has no verified as-of date (`latest_data` is null). `meta.total` counts all listed options on one page, without pagination. Invalid input or 404 exits 2, blocks and rate limits 4, network failures 5 and inconsistent or unsupported pages 6.

No separate terms of use, open data licence or commercial reuse grant identified in the [help centre](https://sunshoweronline.com.au/help-centre/) or [privacy policy](https://sunshoweronline.com.au/privacy-policy/). Check permission for your use.
See [source notes](references/source-notes.md).

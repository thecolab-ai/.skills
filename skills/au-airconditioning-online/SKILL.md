---
name: au-airconditioning-online
description: "Search Airconditioning Online Australia by model or brand for air conditioner, installed package, indoor unit and accessory prices with listed cooling and heating kW. No sizing advice, quotes, delivery costs or installation checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Airconditioning Online"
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
  thecolab.source_url: "https://www.airconditioning-online.com.au/"
  thecolab.allowed_domains: "www.airconditioning-online.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Au Airconditioning Online

Read a public product search from [Airconditioning Online](https://www.airconditioning-online.com.au/)
for one brand or model code. Use letters, digits, spaces, dots and hyphens.
Quote multiword brands such as `"Mitsubishi Electric"`.

```bash
python3 skills/au-airconditioning-online/scripts/cli.py MSZ-AP25
python3 skills/au-airconditioning-online/scripts/cli.py DAIKIN --page 2 --json
python3 skills/au-airconditioning-online/scripts/cli.py AH24S2S --json
```

- Return the product title, URL, listed categories and whole displayed
  price or range. Quote a struck original price (`original_price_text_aud`)
  and advertised saving (`saving_text_aud`) separately when present.
  Section 4 of the [terms](https://www.airconditioning-online.com.au/terms/)
  says prices include GST, exclude delivery and can change without notice.
  Keep installed packages and location labels distinct from systems,
  indoor or outdoor units, and accessories. Search results can be related
  items. No exact-match, installation, availability or compatibility guarantee.
- `cooling_kw` and `heating_kw` come from the listing summary. A product
  page may also give `rated_cooling_kw` and `rated_heating_kw` in a model
  specification table. If `capacity_conflicts` is present, quote both
  labelled values and flag the discrepancy. Missing labels are unknown.
  No energy consumption, sizing advice or price calculation.
- Report source URL and retrieval time (UTC). Search pages have no verified
  update time. A single result may redirect to a product. Report its page
  revision and any offer expiry dates separately.
- One page per request. Follow next_page until null. A multi-page result
  has unknown total and is partial. Keep missing_prices and skipped visible.
  Invalid input exits 2. Some pages refuse access even from
  home connections. Blocks exit 4, network failures 5 and changed pages 6.
  Respect retry_after and do not bypass blocks.

© Airconditioning Online. Section 12 permits copying and printing portions
only to place an order. No open licence identified. Respect the source terms.
[robots.txt](https://www.airconditioning-online.com.au/robots.txt) disallows
automated access to this path for named crawlers including GPTBot and ClaudeBot.
Check that your use is allowed. See [source notes](references/source-notes.md).

A confirmed empty search succeeds with a note about coverage. Missing or conflicting results exit 6.

---
name: nz-asb-unit-prices
description: "Look up New Zealand ASB KiwiSaver and ASB Investment Funds sell prices per unit, preserving price dates where published and flagging stale or zero entries. No historical form requests, returns, trading quotes or advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "ASB Bank Limited"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.asb.co.nz/kiwisaver/unit-prices.html"
  thecolab.allowed_domains: "www.asb.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ASB fund unit prices

[ASB robots.txt](https://www.asb.co.nz/robots.txt) disallows automated access
to both price table paths. Check that your use is allowed.
[ASB terms and conditions](https://www.asb.co.nz/documents/terms-and-conditions.html)
list product conditions. No open licence or commercial reuse permission identified.
Credit ASB Bank Limited and confirm permission before redistribution.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --scheme investment --json
```

- Default `kiwisaver` reads [ASB KiwiSaver Scheme](https://www.asb.co.nz/kiwisaver/unit-prices.html)
  sell prices with per-fund dates. Quote each date in New Zealand time.
- `investment` reads [ASB Investment Funds](https://www.asb.co.nz/investment-advice/unit-prices.html).
  Dates and freshness are unknown. Never report the default form date as a price date.
- Both commands return one complete table section. Report partial coverage and
  warnings. Zero and stale prices have null `sell_price`. Never quote the raw
  value as current. Prices are per unit, currency unspecified in the tables.
- ASB says prices usually lag by two business days. The price applied depends
  on acceptance and processing. No transaction quotes, history, fund returns,
  account access or advice. See [source notes](references/source-notes.md).

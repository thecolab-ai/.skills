---
name: nz-simplicity-returns
description: "Read Simplicity New Zealand investment fund and KiwiSaver returns from one month to ten years, before tax and after fund management fees. No forecasts, fee comparison or personal account data."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Simplicity NZ Limited"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://simplicity.kiwi/investment-funds/performance"
  thecolab.allowed_domains: "simplicity.kiwi"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Simplicity fund performance

Read the issuer's [investment funds](https://simplicity.kiwi/investment-funds/performance)
or [KiwiSaver](https://simplicity.kiwi/kiwisaver/performance) table.
Use nz-kiwisaver-funds for Sorted comparisons of fees and risk across providers.

```bash
python3 scripts/cli.py investment --json
python3 scripts/cli.py kiwisaver --json
python3 scripts/cli.py investment --fund "NZ Cash"
```

- Select the scheme explicitly. Optional `--fund` matches a case-insensitive
  name fragment and may return several funds. Keep the full fund name and
  scheme together. Names recur across schemes with different returns.
  “Hedged” excludes Unhedged. “Homes & Income” also works. Investment
  results include the published category when available. If a category
  heading is absent, report the returns without inferring that category.
- Quote the reporting end date in NZ, period, percentage, source and UTC
  retrieval time. Returns are before tax and after fund management fees.
  Multi-year figures are annualised. Missing periods are unknown. Report any
  unreadable funds named in `meta.skipped` with `meta.skipped_count`.
- Keep the NZ Cash predecessor history and Defensive benchmark change with
  the relevant rows. Past returns give no assurance of future performance.
  No personal returns, forecasts or investment recommendations.
- © Simplicity. The [privacy policy](https://simplicity.kiwi/privacy-policy)
  covers personal information. No open licence or commercial reuse grant
  identified for these tables. Credit Simplicity and check permission before
  reuse. See [source notes](references/source-notes.md).

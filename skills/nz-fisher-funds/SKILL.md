---
name: nz-fisher-funds
description: "Look up New Zealand Fisher Funds returns for KiwiSaver, managed funds and legacy investment products by fund name. Includes report date, time periods and historic tax treatment. No personal balances, advice or forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Fisher Funds Management Limited"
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
  thecolab.source_url: "https://fisherfunds.co.nz/funds-and-performance"
  thecolab.allowed_domains: "fisherfunds.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Fisher Funds performance

Read the dated [performance tables](https://fisherfunds.co.nz/funds-and-performance).

```bash
python3 skills/nz-fisher-funds/scripts/cli.py
python3 skills/nz-fisher-funds/scripts/cli.py --product kiwisaver --fund "Default Fund" --json
```

Omit filters for all seven tables. Fund names match substrings ignoring
case, accents and quote style. “Cash Plus” matches CashPlus and “and” matches
an ampersand. Product choices are `kiwisaver`, `managed-funds`, `premium-service`,
`investment-funds`, `lifesaver`, `investment-series` and `futureplan`.
Keep the product, full fund or strategy label, footnote, report date,
source URL and UTC retrieval time together. Names recur across schemes.

- Returns are percentages (decimal strings in JSON). Starred columns are
  annualised when the period exceeds a year. A dash gives null and
  `partial` true. Keep unavailable returns unknown. Report any
  `meta.skipped_count` with the names and reasons in `meta.skipped`.
- Figures are after management fees, before tax, excluding entry, exit and
  brokerage fees. Tax credits can apply. Older LifeSaver, Investment Series
  and FuturePlan history includes after-tax figures. Preserve the row note.
- KiwiSaver table inception dates can differ from start dates in the text,
  including Cash, CashPlus and Default. Label each date by its source.
  Keep any declared interest rate separate from historic returns.
  Fund names and investment strategies may have changed.
- Past results cannot predict future returns. Avoid rankings and advice.
  Check scheme documents for terms and availability.

© Fisher Funds Management Limited. [Digital platform terms](https://fisherfunds.co.nz/digital-products-terms-conditions)
limit electronic copies and storage to viewing or personal use. Public display
or distribution requires written consent. No commercial reuse assumed.

See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
with Python for offline checks or `scripts/smoke_test.py` for one live check.

Fisher Funds’ robots.txt excludes /search/, outside the performance page used here.

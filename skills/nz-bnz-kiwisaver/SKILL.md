---
name: nz-bnz-kiwisaver
description: "Look up New Zealand BNZ KiwiSaver Scheme buy and sell unit prices by valuation date shown, or trailing fund returns after management fees and before tax. Includes Default Fund. No account balances, historical price series or advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Bank of New Zealand"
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
  thecolab.source_url: "https://www.bnz.co.nz/personal-banking/kiwisaver/compare-kiwisaver-funds"
  thecolab.allowed_domains: "www.bnz.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# BNZ KiwiSaver Scheme

Run from the repository root with Python. Each lookup reads one full table.

```bash
python3 skills/nz-bnz-kiwisaver/scripts/cli.py prices
python3 skills/nz-bnz-kiwisaver/scripts/cli.py returns --fund "Default Fund" --json
```

Both commands accept `--json` and an optional `--fund` with the exact name, ignoring case and the final word Fund. Omit the filter to list all funds.

- **prices** gives buy and sell prices in NZD per unit. Preserve the four decimal places. BNZ warns these may not be the latest prices. Transactions may use different prices.
- **returns** gives historical percentages after management fees and before tax. Only periods labelled per annum are annualised. Preserve `n/a` as unavailable. See the inception dates in the note when quoting since-inception returns.

Always include `meta.latest_data` (New Zealand date on the selected table), `meta.note`, source URL and UTC retrieval time. The tables have different reporting dates. Do not present a past return as a forecast or transaction quote.

[BNZ website terms](https://www.bnz.co.nz/about-us/governance/terms-and-conditions#website-terms-and-conditions) provide general information for New Zealand residents only. Copyright and trademarks are protected. Unauthorised use and interference with normal operation are prohibited. No open reuse licence is stated.

See [source notes](references/source-notes.md) for date checks and errors. Run `scripts/test_contract.py` with Python for offline tests or `scripts/smoke_test.py` for fixtures and a live price check.

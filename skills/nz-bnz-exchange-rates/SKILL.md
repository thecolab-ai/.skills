---
name: nz-bnz-exchange-rates
description: "Look up Bank of New Zealand (BNZ) indicative international payment exchange rates by currency code, in foreign units per NZ dollar, with separate send and receive rates. No cash, conversions, historical rates or quotes."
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
  thecolab.source_url: "https://www.bnz.co.nz/personal-banking/international/exchange-rates"
  thecolab.allowed_domains: "www.bnz.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# BNZ international payment exchange rates

Read [Bank of New Zealand indicative rates](https://www.bnz.co.nz/personal-banking/international/exchange-rates).

```bash
python3 scripts/cli.py --code USD
python3 scripts/cli.py --code CNY --json
python3 scripts/cli.py --country Samoa --json
python3 scripts/cli.py --json
```

- Choose one code or a fragment of BNZ's country label. Country searches
  ignore case, macrons, quotes and dash styles. Keep all matches.
- Give the currency code and **foreign units per NZD 1**. You receive
  applies to receiving an international payment or crediting an NZD
  account from foreign currency. You send applies in the other direction.
  Keep both labels and the original precision. Null means no rate shown.
- These indicative rates apply to individual transactions up to NZD 99,999.
  Rates include a margin and can change without notice. Larger transfers
  have separate pricing. `meta.volume_thresholds_nzd` lists the published
  bands when available. Only the first band has rates here. No transaction quotes, cash or card rates,
  conversions, fee totals or transfers.
- Report the source URL, NZ effective time and UTC retrieval time.
  BNZ updates on business days only. Flag rates over 24 hours old as
  potentially stale. Results cover a single page. Report any
  `meta.skipped_count` and `meta.skipped` codes that failed verification.
  A requested code that failed verification exits 6.
- © Bank of New Zealand. [Website terms](https://www.bnz.co.nz/about-us/governance/terms-and-conditions#website-terms-and-conditions)
  prohibit unauthorised use, interference with normal operation and IP
  infringement. Access can be limited. No open licence or commercial reuse
  grant identified. See [source notes](references/source-notes.md).

BNZ robots.txt excludes API, content and feed paths but permits this public exchange rates page.

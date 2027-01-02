---
name: nz-q-card-fees
description: "Look up New Zealand Q Mastercard and Q Card standard interest rates and credit fees, including account, establishment, cash advance and international transaction fees where listed. Excludes promotional offers, default fees, calculations and personal credit terms."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Q Cards New Zealand"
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
  thecolab.source_url: "https://www.qcard.co.nz/fees-and-charges/"
  thecolab.allowed_domains: "www.qcard.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Q Mastercard and Q Card fees

Use the [New Zealand fee schedule](https://www.qcard.co.nz/fees-and-charges/)
for standard annual interest rates and credit fees.
Cloud networks can receive intermittent HTTP 403 responses. If blocked,
run from a home connection.

```bash
python3 scripts/cli.py mastercard
python3 scripts/cli.py card --json
```

- Select `mastercard` for Q Mastercard or `card` for Q Card.
  Keep the product name and each amount with its published terms.
  Percentages can be annual interest or a transaction fee. Dollars are NZD.
  The annual account fee and its instalments describe the same charge.
- `quoted_amounts` preserves printed amounts in order. Use `terms` to
  distinguish ATM and teller charges, extra costs and conditions.
  Report skipped rows and missing labels when `partial` is true.
  The count covers rows present in the two selected sections.
- Excludes default and collection charges, special offers and individual
  disclosures. No effective date is stated for these sections. Quote the
  source and UTC retrieval time and state that rates and fees can change.

The schedule is a summary. Refer to the
[Q Mastercard terms](https://www.qcard.co.nz/cardholder-terms-and-conditions)
or [Q Card terms](https://cdn-nzcards.humm-group.com/qmc/uploads/qtermsconditions5Nov2018.pdf)
and individual disclosure for contractual conditions. No open licence or
general commercial reuse permission identified. MIT covers the code.

See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
with Python for offline tests or `scripts/smoke_test.py` for fixtures and a live request.

Robots.txt permits access to the fee page.

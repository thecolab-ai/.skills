---
name: nz-bnz-credit-cards
description: "Read BNZ New Zealand personal credit card purchase and cash advance rates, half-yearly fees, credit and ATM limits, interest-free days and repayment terms. No business cards, rewards estimates or advice."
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
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.bnz.co.nz/personal-banking/credit-cards/compare-credit-cards"
  thecolab.allowed_domains: "www.bnz.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# BNZ personal credit cards

Read the two personal cards in the [BNZ comparison](https://www.bnz.co.nz/personal-banking/credit-cards/compare-credit-cards)
in one request. From this skill folder run

```bash
python3 scripts/cli.py
python3 scripts/cli.py --json
```

Include the source URL, UTC retrieval time and notice. BNZ does not date
these rates (`latest_data` is null). Freshness is unknown. Rates are
variable and fees can change. Lending criteria and other charges apply.

- Interest rates are percentages per annum. Account and joint/additional
  card fees are **half-yearly**, in NZ dollars. Keep the repayment rule
  intact. The ATM limit covers cash advances over 24 hours.
- Interest-free days are a maximum for purchases and require the full
  current statement balance paid by each due date.
- This covers selected terms of the two comparison tables. Separate cash
  advance transaction fees may apply. Excludes rewards, insurance,
  eligibility, applications, business and discontinued cards.

- © Bank of New Zealand. [Website terms](https://www.bnz.co.nz/about-us/governance/terms-and-conditions#website-terms-and-conditions)
  prohibit unauthorised use, interference with normal operation and IP
  infringement. Access can be limited. No open licence or commercial reuse
  grant identified. See [source notes](references/source-notes.md).

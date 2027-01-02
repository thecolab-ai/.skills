---
name: nz-unity-deposit-rates
description: "Look up indicative New Zealand Unity Credit Union savings and term deposit interest rates, whole-balance tiers, deposit limits, age restrictions and interest payment options. Excludes loans, transaction accounts and personalised quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Unity Credit Union"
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
  thecolab.source_url: "https://unitymoney.co.nz/about-us/interest-rates/"
  thecolab.allowed_domains: "unitymoney.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Unity Credit Union deposit rates

Use [Unity’s NZ rates page](https://unitymoney.co.nz/about-us/interest-rates/)
for savings and fixed-term deposits.

```bash
python3 skills/nz-unity-deposit-rates/scripts/cli.py savings
python3 skills/nz-unity-deposit-rates/scripts/cli.py term --json
```

- Report indicative annual percentages and NZD balance bands or terms.
  Rates can change without notice. Unity describes savings as secured shares.
- Include the conditions beside each account. Savings tiers apply to the
  whole balance. State age limits, online requirements and restrictions
  on new accounts. For term deposits include minimums, maximum and
  payment options. [Early withdrawal conditions](https://unitymoney.co.nz/invest-and-save/term-deposit/)
  can reduce or eliminate interest.
- No effective date is stated for these rate tables. Report freshness
  as unknown and cite the source URL and UTC retrieval time.
- Report skipped rows when partial. Totals cover the chosen section of
  one page. No applications, account access or eligibility decisions.

Source Unity Credit Union. [Legal terms](https://unitymoney.co.nz/about-us/legal-ts-and-cs/)
include membership and product conditions. No open licence or commercial
reuse permission identified. See [source notes](references/source-notes.md).
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live with Python.

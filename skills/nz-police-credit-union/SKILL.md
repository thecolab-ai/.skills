---
name: nz-police-credit-union
description: "Read New Zealand Police Credit Union interest rates for home loans, personal loans, overdrafts, term deposits and savings accounts by term, security or tier for eligible members. Published rates only, no fees, qualification decisions or personalised quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Police and Families Credit Union"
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
  thecolab.source_url: "https://www.policecu.org.nz/about-us/rates/"
  thecolab.allowed_domains: "www.policecu.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Police Credit Union interest rates

Read one section of the [Police Credit Union rate tables](https://www.policecu.org.nz/about-us/rates/).
The credit union offers products in NZ to people eligible for membership.

```bash
python3 scripts/cli.py home
python3 scripts/cli.py personal --json
python3 scripts/cli.py term --json
python3 scripts/cli.py accounts
```

The full table headings also work, for example `"Term Deposits"`.

- Quote `rate_text` as printed, including annual units, "From", ranges
  and NZD security or balance limits. Keep the product and term together.
- For home loans include the standard deposit threshold and possible
  high-LVR margin. Default interest gives an extra margin over the
  applicable rate. Personal lending includes overdrafts and Flexi Cash.
- For [term deposits](https://www.policecu.org.nz/term-deposits/) give
  minimum, combined maximum, payout options, compounding threshold and
  maturity options. For [accounts](https://www.policecu.org.nz/accounts/)
  include bonus conditions and both Future Saver age statements. The
  product card and fine print use different age descriptions. Leave
  eligibility unresolved. Base,
  bonus and combined rates appear separately. Never add them together.
- State skipped rows and warnings. Keep verified conditions when others
  are missing. Report missing conditions as unknown and link the product page. Cite the source URL
  and UTC retrieval timestamp. No effective date is stated. Freshness
  is unknown and rates may change. Check with the credit union.
- No fees, cash promotions, member eligibility decisions, applications,
  early withdrawal terms or individual rate quotes.

[Website terms](https://www.policecu.org.nz/terms-of-use/) describe the
information as preliminary and general, with no assurance of accuracy,
currency or completeness. © Police Credit Union, all rights reserved.
No open licence or commercial reuse grant identified. See [source notes](references/source-notes.md).

Run `scripts/test_contract.py` with Python for offline tests or
`scripts/smoke_test.py` for the fixtures and live sources.

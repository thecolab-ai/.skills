---
name: nz-bnz-rates
description: "Look up BNZ New Zealand home loan rates and low equity premiums, term deposit interest, Term PIE returns and Rapid Save interest and withdrawal fees. Public rates only, no quotes or calculations."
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
  thecolab.source_url: "https://www.bnz.co.nz/personal-banking/investments/rates"
  thecolab.allowed_domains: "www.bnz.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# BNZ personal rates

Run one lookup from the repository root. Add or remove `--json` on any command.

```bash
python3 skills/nz-bnz-rates/scripts/cli.py investments --json
python3 skills/nz-bnz-rates/scripts/cli.py mortgages
python3 skills/nz-bnz-rates/scripts/cli.py rapid-save --json
```

- **investments** returns separate term deposit interest and Term PIE return tables. Include the minimum, total deposit limits and payment conditions. Term PIE is an investment subject to risk. This lookup excludes YouWealth.
- **mortgages** returns advertised Standard, TotalMoney, Rapid Repay and Mortgage One rates and a separate low equity premium table by loan-to-value ratio. Keep equity and product restrictions with the rates. Leave `n/a` as unavailable. Excludes personalised discounts, top-up offers and loan fees.
- **rapid-save** covers credit interest, monthly account fee and withdrawals. Include the deposit limit, bank month definition and withdrawal exceptions. Excludes overdrafts, cards and other accounts.

Report percentages per annum, NZD amounts and the source URL. These single-page tables have no published effective date. `meta.effective_date` is null and freshness is unknown. The UTC retrieval time dates the lookup only. Rates may change. Do not infer eligibility or calculate a personalised rate.

JSON contains `meta` with total rows and completeness for the selected tables, and one result per table with labelled rows and conditions. Errors have empty results and exit 2 for input, 4 for blocks or rate limits, 5 for network failure or 6 for changed data.

[BNZ website terms](https://www.bnz.co.nz/about-us/governance/terms-and-conditions#website-terms-and-conditions) limit information to New Zealand residents for general information. Copyright and trademarks are protected. Unauthorised use and interference with site operation are prohibited. No open reuse licence is stated.

Run `scripts/test_contract.py` with Python for offline checks or `scripts/smoke_test.py` for fixtures and one live request. The fixtures retain trimmed table structures and factual labels and rates, with synthetic fee and condition examples.

See [source notes](references/source-notes.md) for pages and parser assumptions.

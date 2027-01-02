---
name: au-bankwest-home-loans
description: "Look up Australian Bankwest home loan rates and comparison rates by product, owner or investor, repayment type and fixed term. Includes LVR tiers, conditional offers and fees. No quotes, advice or repayments calculator."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Bankwest"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://open-api.bankwest.com.au/bwpublic/cds-au/v1/banking/products"
  thecolab.allowed_domains: "open-api.bankwest.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bankwest home loans

Run from the skill folder. Select one current Bankwest product.

```sh
python3 scripts/cli.py simple --purpose owner --repayment principal --json
python3 scripts/cli.py variable-package --purpose investor --json
python3 scripts/cli.py fixed --months 12 --json
python3 scripts/cli.py fixed-package --months 24 --repayment interest-only --json
```

`simple` and `variable-package` cover Simple and Complete Variable.
`fixed` and `fixed-package` cover Fixed Rate and Complete Fixed.
Omit optional filters for all rows on that product. Choose `owner` or
`investor` for purpose and `principal` (principal and interest) or
`interest-only` for repayment. Months match an exact fixed period.

- Quote the annual rate and comparison rate together. Both are decimal
  fractions, as are the loan-to-value ratio (LVR) limits in PERCENT tiers.
  For example, 0.8 means 80%. Preserve the bounds as published.
- Keep every row's purpose, repayment type, term and tier conditions.
  Read `tiers[].applicabilityConditions` before quoting any rate. Government
  5% Deposit Scheme offers can share LVR bands with general rates. Never
  assume eligibility or combine them.
- Include applicable `meta.product` limits, eligibility and fees. Amounts
  are AUD. A variable fee with no figure is unknown. Preserve minimum
  charges and the package fee period, including wording in `additionalInfo`.
  Distinguish the individual loan minimum from aggregate package borrowing.
  Never subtract a discount from a fee that already includes it.
- Read `meta.product.features` for offset, redraw, extra repayments and
  fixed-term rollover wording. The feed can omit offset percentages and
  account fees. Check the [fixed](https://www.bankwest.com.au/home-loans/fixed-rate)
  or [variable](https://www.bankwest.com.au/home-loans/variable-rate) page
  before quoting those terms. Report `meta.skipped_count` and names for
  any skipped rates, fees, discounts, features or product conditions.
  A skipped discount identifies the fee position. The displayed charge
  remains available and any reduction is unknown.
- Include the source URL, product update (`latest_data`), UTC retrieval time,
  returned versus total rows, warnings and skipped positions if partial.
  Exit 2 means invalid input or no match, 4 blocked, 5 unavailable and 6
  incomplete or unverifiable data.

[Bankwest's comparison rates](https://www.bankwest.com.au/rates/home-loan-rates)
assume a $150,000 loan over 25 years. Other amounts and terms can change
the comparison. Some costs and savings are excluded. Check product minimums
separately. No personalised quote, repayment calculation or advice.

[Bankwest](https://www.bankwest.com.au/support/open-banking/developers)
allows unauthenticated access to public product data for uses including
comparison. Attribute Bankwest. General redistribution rights are unconfirmed.
See [source notes](references/source-notes.md).

The API host returned HTTP 403 for robots.txt.

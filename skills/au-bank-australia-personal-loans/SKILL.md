---
name: au-bank-australia-personal-loans
description: "Look up Bank Australia personal loan and car loan rates, comparison rates, fees, minimum amounts and conditions for lifestyle, clean energy and vehicle loans in Australia. No quotes, advice or applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Bank Australia"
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
  thecolab.source_url: "https://public.cdr.bankaust.com.au/cds-au/v1/banking/products"
  thecolab.allowed_domains: "public.cdr.bankaust.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bank Australia personal loans

Run from the skill folder. Select one current product.

```sh
python3 scripts/cli.py car --json
python3 scripts/cli.py lifestyle --json
python3 scripts/cli.py clean-energy --json
```

- Quote each annual interest and comparison rate together. Both are decimal
  fractions. Keep the vehicle conditions in each row's `additionalInfo`.
  Include `meta.notice` with the comparison example and limitations.
- Read `meta.product` for loan constraints, fees, discount eligibility,
  features and bank links. Amounts are AUD. Missing figures are unknown.
  Never deduct a conditional waiver or infer the user's eligibility.
- Report source URL, product update, UTC retrieval time, returned and total
  rates, warnings and skipped positions if partial. Each skipped entry
  names a rate, fee, feature, constraint or eligibility rule. Skipped fees have unknown amounts and waivers.
  A missing fee schedule has no row position. Exit 2 means invalid
  input, 4 blocked, 5 unavailable and 6 unverifiable data.

**Used vehicle age and term are unresolved in the feed.** Its P7Y period
appears even on the used combustion vehicle row. Its age wording also
differs from the bank's [used car](https://www.bankaust.com.au/banking/car-loans/used-car-loan)
and [EV](https://www.bankaust.com.au/banking/car-loans/electric-vehicle-loan)
pages. Flag the discrepancy and refer to those pages for the conditions.
On 27 December 2026 both pages described used vehicles up to seven years
old and a maximum five-year term. The EV FAQ included New Zealand citizens
or permanent residents, while the feed listed Australian residency only.
Keep these sources separate and recheck the FAQ for residency questions.
Read the feature text in full. The car loan's REDRAW entry says redraw is unavailable.
The [Lifestyle](https://www.bankaust.com.au/banking/personal-loans/lifestyle-personal-loan)
feed includes an EV waiver whose applicability is unclear.
[Clean Energy](https://www.bankaust.com.au/banking/personal-loans/clean-energy-personal-loan)
is limited to eligible upgrades. The feed doesn't enumerate them.

[Bank Australia](https://www.bankaust.com.au/support/developer) provides
unauthenticated access to public product reference data. Attribute Bank
Australia. General redistribution rights are unconfirmed.
See [source notes](references/source-notes.md).

A verified empty personal loan catalogue exits 0 with `results: []`. Unreadable data still exits 6.

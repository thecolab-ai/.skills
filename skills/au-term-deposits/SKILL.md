---
name: au-term-deposits
description: "Look up Australian fixed term deposit rates by bank and term in months for Bankwest, ME Go and myBOQ. Returns payment frequencies, balance tiers and published conditions. Excludes other deposits, calculators and advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Bankwest, ME Bank and Bank of Queensland"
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
  thecolab.allowed_domains: "open-api.bankwest.com.au, api.cds.mebank.com.au, api.cds.boq.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian term deposits

Read one personal term deposit product from its bank's public Consumer Data
Right (CDR) API. Choose `bankwest`, `mego` or `myboq`. Bank names also
accept display spellings such as `"ME Go"` and `myBOQ`. Run from this folder.

```sh
python3 scripts/cli.py bankwest --months 12 --json
python3 scripts/cli.py mego --months 6 --json
python3 scripts/cli.py myboq --json
```

Omit `--months` for every fixed rate row on that product. Match only exact
`additionalValue` terms (P12M means 12 months). Do not interpolate from tier
boundaries. Excludes BOQ Premier Investment and Farm Management products,
negotiated quotes, personal accounts and promotions outside the feed.

- Report each annual rate as a decimal fraction (0.01 means 1% p.a.) with
  its term and payment timing. MATURITY pays at term end. PERIODIC uses
  `applicationFrequency` (P1M monthly, P3M quarterly). P1D is daily calculation.
- Include AUD balance limits, tier units and methods, conditions,
  eligibility and early withdrawal rules from the row and `meta.product`.
  Attribute eligibility to the feed. The myBOQ new-customer page lists
  narrower residency criteria than its feed. Do not infer eligibility.
  Missing information is unknown. Include the bank's terms link. No advice.
- Give `latest_data` (product update in source time), UTC retrieval time,
  source URL, warnings, returned and total rate counts. Flag partial results
  and list skipped positions and term names. If rates disagree for identical conditions,
  all rows in that conflict are skipped. Check current pricing directly with the bank.
  Exit 2 covers no exact term or bad input, 4 blocked, 5 unavailable and 6
  incomplete catalogue or unverifiable data. A verified zero-count catalogue
  returns no rows and a warning. Product details and rates remain unknown.

## Access and terms

[CDR product data access](https://www.cdr.gov.au/rollout) includes businesses
such as comparison sites. [Bankwest](https://www.bankwest.com.au/support/open-banking/developers)
describes unauthenticated GET access. See also the policies of
[ME Bank](https://www.mebank.com.au/home/banking-on-the-go/open-banking-me)
and [BOQ](https://www.boq.com.au/personal/help-and-support/forms-and-important-information/open-banking).
General redistribution rights unconfirmed. Attribute the bank and check
permissions before republication. Requests for the API hosts' robots.txt
returned 403. See [source notes](references/source-notes.md).

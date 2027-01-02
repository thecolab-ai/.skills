---
name: au-digital-bank-accounts
description: "Find Australian savings and transaction accounts by name at ING, Macquarie, Ubank and Up. Returns published deposit rate components, tiers, bonus conditions, fees and terms. No personal data, calculations, loans, term deposits or advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "ING Australia, Macquarie Bank, Ubank and Up"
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
  thecolab.source_url: "https://id.ob.ing.com.au/cds-au/v1/banking/products"
  thecolab.allowed_domains: "id.ob.ing.com.au, api.macquariebank.io, public.cdr-api.86400.com.au, api.up.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian digital bank accounts

Read public CDR product data from one bank in this folder. Choose `ing`,
`macquarie`, `ubank` or `up`. Omit the account for a list. Use the exact
name or a unique case-insensitive substring for full product details. Names that differ only in accents, punctuation or spacing can return multiple products.

```sh
python3 scripts/cli.py ing --json
python3 scripts/cli.py ing "Savings Booster" --json
python3 scripts/cli.py macquarie "Macquarie Savings Account" --json
python3 scripts/cli.py ubank "Save account" --json
python3 scripts/cli.py up "Up Saver" --json
```

All output is JSON. The list is limited to the bank's CURRENT transaction
and savings account category, including business accounts. A name lookup
checks the catalogue before reading the matching detail. No sign-in or
personal accounts. No advice, comparisons or estimates.

- Preserve `depositRates` individually. Rates are decimal fractions (0.01
  means 1%). Keep each tier's bounds, unit and application method, calculation
  and payment frequency, eligibility, introductory duration, applicability
  conditions and additional text with the component. Never sum components
  or infer the rate for a person. Keep currencies, fee methods, discounts,
  exceptions and durations with fees. Missing or empty values mean unknown.
- Report `isTailored`, disclosure links and warnings, the bank's source URL,
  `latest_data` (newest returned product update with source offset) and UTC
  retrieval time. Product update and effective timestamps do not certify
  current pricing. Report any conflict between a structured introductory
  duration and the month count in the bank’s rate text. Keep both values.
  Check the linked terms for updates.
- Report returned count and catalogue total. When partial, name skipped
  product IDs or positions and reasons. A malformed detail for one of
  several matching products can leave a partial result. Never present an
  incomplete set of rate components as a verified product. A paginated or inconsistent catalogue
  fails closed. Exit 2 means invalid input, no match in a populated catalogue or ambiguity, 4 blocked,
  5 unavailable and 6 changed or unverified data.

## Access and terms

The [CDR rollout](https://www.cdr.gov.au/rollout) describes public product
reference data access for businesses including comparison sites. See
[ING](https://www.ing.com.au/open-banking.html),
[Macquarie](https://www.macquarie.com.au/digital-banking/open-banking.html),
[Ubank](https://broker.ubank.com.au/cdr/apis) and [Up](https://up.com.au/cdr-policy/).
No general licence for redistribution was verified. Attribute the bank and
check permissions before republication. See [source notes](references/source-notes.md).

A verified response listing no accounts succeeds with empty results.

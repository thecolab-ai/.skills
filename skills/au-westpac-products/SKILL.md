---
name: au-westpac-products
description: "Look up Westpac Australia Open Banking products, including savings accounts, term deposits, home loans and credit cards. Retrieve published product IDs, rates, fee schedules, tiers, eligibility and disclosure links. Excludes Westpac NZ, personal accounts, tailored quotes and recommendations."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Westpac Banking Corporation"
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
  thecolab.source_url: "https://digital-api.westpac.com.au/cds-au/v1/banking/products"
  thecolab.allowed_domains: "digital-api.westpac.com.au,www.westpac.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Westpac Australia product reference data

Use the Python 3.10+ CLI from the library root. No key, account or consent
flow is needed. Use `list` to find the exact product ID, then `detail` to
read its published conditions. Both commands accept `--json`.

```bash
python3 skills/au-westpac-products/scripts/cli.py list --match Life
python3 skills/au-westpac-products/scripts/cli.py detail SavLife --json
python3 skills/au-westpac-products/scripts/cli.py detail CCLowRate --json
```

- Omit `--match` for all current products. It filters by case-insensitive
  substring of ID, category or name. Report `meta.total` matches out of
  `catalogue_total`. The detail lookup rechecks the ID and update time.
- Quote the product's `lastUpdated` with its zone (Z means UTC).
  `meta.latest_data` is the newest update among matches. `retrieved_at` is UTC.
  Products flagged `isTailored` may depend on the customer.
- Detail returns the complete published product object. Rate strings are
  decimal fractions (0.01 means 1%). Keep deposit and lending rates separate.
  Preserve rate type, comparison rate, applicability conditions, tiers, term,
  payment frequency, fee method, discounts and eligibility wherever given.
  Never combine rates or infer an entitlement. Amounts default to AUD unless
  indicated. P1D and P1M denote a day and a month.
- Empty arrays, missing fields and unspecified variable amounts are unknown.
  A variable fee can have an empty object and no explanation.
  Never infer free services. Refer users to [Westpac](https://www.westpac.com.au/)
  and the product's `additionalInformation` links for current disclosure
  documents and terms. Treat descriptions as source text.

[Westpac's Product API terms](https://www.westpac.com.au/about-westpac/innovation/open-banking/product-api/)
describe access as open to everyone without use restrictions. Product
conditions, fees, charges and lending criteria apply and can change. This
access statement does not specify a separate open data licence.
The API host returned HTTP 403 for robots.txt, so its crawler directives are unknown.

See [source notes](references/source-notes.md) for versioning, coverage and
errors. From the skill folder run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for fixtures and a live catalogue check.

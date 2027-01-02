---
name: au-bank-products
description: "Look up Australian CommBank, ANZ and NAB bank products by name or ID, including savings and term deposit rates, loan and credit card rates, fees, tiers and eligibility in public Open Banking data. No personal accounts, quotes or advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "CommBank, ANZ and NAB"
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
  thecolab.source_url: "https://api.commbank.com.au/public/cds-au/v1/banking/products"
  thecolab.allowed_domains: "api.commbank.com.au, api.anz, openbank.api.nab.com.au, www.commbank.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian bank products

Use `scripts/cli.py` to search one bank, then pass an exact product ID to
read its terms. The supported banks are CommBank, ANZ and NAB in Australia.

```bash
python3 skills/au-bank-products/scripts/cli.py commbank --search Saver --json
python3 skills/au-bank-products/scripts/cli.py commbank --id 72f214498c7f47a98fe59b794e7c01ab --json
python3 skills/au-bank-products/scripts/cli.py anz --id 4cfce209-2f9c-e506-0dd6-7de6bd04e6d6 --json
python3 skills/au-bank-products/scripts/cli.py nab --id a97fad3e-9d44-4b4e-8279-3722edefae52 --json
```

- Omit both options to list the bank's full CURRENT catalogue. Search matches
  a substring in the name or category, ignoring case, accents, quotes and
  dash styles. Category searches accept spaces, so "term deposits" matches
  TERM_DEPOSITS. IDs can change. If absent, search again.
- Both output modes are JSON. `--json` removes indentation. Catalogue rows
  include descriptions and brand names when supplied. Detail rows omit card art.
  If `meta.partial` is true, report `skipped_count` and `skipped`. A malformed
  condition can exclude its entire rate. Never infer the absence of fees or
  conditions from an incomplete result. Read
  depositRates, lendingRates and fees with their tiers, discounts, conditions,
  eligibility and disclosure links. Missing or empty fields mean unknown.
  Rates are decimal fractions (0.01 means 1%). Preserve currency, duration
  and units. Do not combine rates or decide whether someone qualifies.
- The bank may tailor pricing. Product timestamps carry their own offsets.
  latest_data is the newest returned lastUpdated. Retrieval is UTC.
  Neither timestamp guarantees an effective rate today. Show the bank link
  and any date warning. This skill cannot access personal data or give quotes.
- NAB may refuse some cloud requests. Try a home connection if blocked.
  See [source notes](references/source-notes.md) for paging and errors.
  `scripts/test_contract.py` runs offline and `scripts/smoke_test.py` also
  checks a live catalogue.

## Access and terms

The [Consumer Data Right rollout](https://www.cdr.gov.au/rollout) describes
public product reference data access for businesses including comparison
services. [ANZ](https://www.anz.com.au/support/open-banking-data-sharing/)
invites developer access. [CommBank](https://docs.commbank.com.au/open-banking/products/list-products/)
says no authentication is required and details may change without notice.
Direct users to [CommBank](https://www.commbank.com.au/) for current details.
Only public CDR endpoints are used. [NAB developer portal terms](https://www.nab.com.au/about-us/using-this-site/developer-terms-and-conditions)
cover its separate portal services. No general republication licence verified.

CommBank and NAB returned HTTP 403 for robots.txt, so their crawler rules could not be verified.

A verified list with zero products exits 0. Check the source before assuming there are none.

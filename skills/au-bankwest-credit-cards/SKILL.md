---
name: au-bankwest-credit-cards
description: "Look up Australian Bankwest credit cards by name for purchase, cash advance and balance transfer rates, fees, minimum credit limits, rewards conditions, extra cards and insurance disclosures. No personal offers, advice or applications."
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
  thecolab.allowed_domains: "open-api.bankwest.com.au, www.bankwest.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bankwest credit cards

Run from the skill folder. Omit the filter for the full current Bankwest
credit card catalogue. `--name` matches a case-insensitive name fragment.
The family name on the rates page, such as “Bankwest Qantas Mastercard”,
can match multiple tiers. Report the exact name of each returned card.

```sh
python3 scripts/cli.py --name Zero --json
python3 scripts/cli.py --name Qantas --json
python3 scripts/cli.py --json
```

Read each product separately. Use the card's `source_url`, `lastUpdated`
and `additionalInformation.overviewUri` with the retrieval time in UTC.
`latest_data` is the newest returned product update.

- `lendingRates` are annual decimal fractions. For example, 0.12 means
  12% p.a. Separate purchases, cash advances and ongoing balance transfers.
  Keep each introductory offer with its purpose, duration (P6M means six
  months), conditions and transfer fee. Two offers can have the same term.
- `fees` includes fixed AUD charges and transaction rates as decimal
  fractions. Include minima, caps, periods (P1Y means yearly) and any
  conditional discounts. Quote zero only when explicitly published.
- Include the minimum AUD credit limit in `constraints`, relevant
  `eligibility` rules and interest-free or transfer conditions in `features`.
  P55D means 55 days. Features also include published extra card, rewards,
  insurance, discount and digital wallet details. Keep bonus conditions and
  eligibility with any amount. The API summarises the offers. Check the
  overview link for full terms and payment stages. Omission means unknown.
- Report returned cards versus total catalogue size, warnings and skipped
  products. On partial responses, `skipped_count` counts omitted cards and
  `skipped_feature_count` counts incomplete benefits on returned cards.
  Check each card's `skipped_features` before describing its benefits.
  A verified zero succeeds. Exit 2 means
  invalid input or no match in a populated catalogue, 4 blocked, 5 unavailable and 6 unverifiable.

These are public product disclosures. Existing customers may have different
terms. No account data, rewards comparison, advice or applications.

[Bankwest's public product APIs](https://www.bankwest.com.au/support/open-banking/developers)
provide unauthenticated access for uses including product comparison.
Attribute Bankwest. General redistribution rights are unconfirmed.
See [source notes](references/source-notes.md).

Bankwest robots.txt excludes /search-results on the website. This lookup uses the separate product API.

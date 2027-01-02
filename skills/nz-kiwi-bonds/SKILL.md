---
name: nz-kiwi-bonds
description: "Fetch New Zealand Treasury Kiwi Bond interest rates for the six-month, one-year, two-year and four-year maturities. Cross-check the annual rates and effective date against the linked official change notice. No wholesale yields, bank deposits, interest calculations or investment advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "New Zealand Debt Management (The Treasury)"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://debtmanagement.treasury.govt.nz/individual-investors/kiwi-bonds/kiwi-bond-interest-rates"
  thecolab.allowed_domains: "debtmanagement.treasury.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Kiwi Bond interest rates

Use `scripts/cli.py` for the [retail Kiwi Bond table](https://debtmanagement.treasury.govt.nz/individual-investors/kiwi-bonds/kiwi-bond-interest-rates)
and its linked change notice. It returns all four maturities in one result.
Neither source is paginated.

```bash
python3 skills/nz-kiwi-bonds/scripts/cli.py --json
```

Omit `--json` for plain text. Quote annual percentages with the maturity
and `effective_from` date in New Zealand. Cite both sources. The notice
supplies the effective date. `meta.latest_data` is the rate page's update
date and each retrieval timestamp is UTC. Rates can change before an
application is processed. This lookup gives no personalised quote or advice.

If either source fails or the tables disagree, report rates as unknown.
See [source notes](references/source-notes.md) for coverage checks.

Results and fixtures adapt New Zealand Debt Management (The Treasury)
material, © Crown copyright, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[Licensing](https://debtmanagement.treasury.govt.nz/copyright-and-licensing)
excludes branding, design elements and separately identified material.
[Terms of use](https://debtmanagement.treasury.govt.nz/terms-use) disclaim
accuracy and liability and allow changes without notice.

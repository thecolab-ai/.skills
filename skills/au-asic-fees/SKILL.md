---
name: au-asic-fees
description: "Australian ASIC fees for business name registration or renewal, company registration, annual review, name reservation, voluntary deregistration and late payment. Includes special purpose company annual reviews. No account balances, deadlines or advice."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Securities and Investments Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://download.asic.gov.au/asic-nga/data/fees-data-current.json"
  thecolab.allowed_domains: "download.asic.gov.au,www.asic.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ASIC company and business name fees

Run from the skill folder. The company, business-name and all commands
read the current column on ASIC's [fee indexation page](https://www.asic.gov.au/for-business-and-companies/forms-and-fees/all-fees/fee-indexation).

```sh
python3 scripts/cli.py company
python3 scripts/cli.py business-name --json
python3 scripts/cli.py all --json
python3 scripts/cli.py annual-review --json
```

- Report the full item, AUD amount, any `company_scope` exclusions, the
  effective date and source. Keep one-year and three-year registration or
  renewal options separate. The company registration item is for a
  proprietary company with share capital.
- `all` covers the indexation summary only. Use `annual-review` for
  ASIC’s [annual company review list](https://www.asic.gov.au/for-business-and-companies/companies/company-annual-review),
  including special purpose companies. The ordinary company reviews appear
  on both pages. Do not infer amounts owed, timing or eligibility.
- If `partial` is true, identify the omissions in `skipped` and give
  `skipped_count`. A missing fee is unknown.
- The current fee year starts on 1 July (checked in Australia/Sydney).
  Retrieval timestamps are UTC. There is no paging. Counts cover
  returned items and verified entries across the selected page. See [source notes](references/source-notes.md).

[ASIC copyright and linking conditions](https://www.asic.gov.au/about-asic/dealing-with-asic/copyright-and-linking-to-our-websites/)
apply. ASIC requires permission to reproduce material outside its listed
exceptions. Check permission before reuse, including commercial use.
Identify ASIC as the source, avoid implying endorsement and open links
in a separate window. No ASIC logos or actual fee amounts are bundled.

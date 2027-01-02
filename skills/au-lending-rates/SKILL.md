---
name: au-lending-rates
description: "Australian monthly housing and business lending rates from the RBA. Compare new and outstanding loans for owner-occupiers, investors, principal-and-interest or interest-only loans and small, medium and large businesses. No bank quotes, repayments or forecasts."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Reserve Bank of Australia"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.rba.gov.au/statistics/interest-rates/"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian lenders' interest rates

Use Python 3.10+ and Australia/Sydney time zone data from the library root.
One public GET reads the [RBA lenders' table](https://www.rba.gov.au/statistics/interest-rates/).

```bash
python3 skills/au-lending-rates/scripts/cli.py housing
python3 skills/au-lending-rates/scripts/cli.py business --json
python3 skills/au-lending-rates/scripts/cli.py all --json
```

- `housing` covers owner-occupier and investment loans from F6, with a
  total and separate principal-and-interest and interest-only rows for each.
  `business` covers three business sizes from F7. A null repayment type
  means the source row has no repayment breakdown. `all` returns both.
- Quote both columns in **percent per annum** with the purpose, repayment
  type, basis and reference month (`meta.latest_data`). The page includes
  variable and fixed rates. Never infer a particular lender's offer or
  calculate a payment.
- Use only the month displayed. The table can lag publication. Report the
  age warning when the reference month began more than 60 days ago.
  Retrieval is UTC. `returned` counts selected rows and `total` counts the
  table's data rows. No paging.
- See [source notes](references/source-notes.md) for checks and errors.

Source: RBA 2026 and Australian Prudential Regulation Authority.
[RBA terms](https://www.rba.gov.au/copyright/) apply to personal and commercial
use of financial data. Attribute the RBA with year, avoid implying endorsement
or improper use and disclose free RBA access if charging users. Third-party
material requires separate permission. [APRA copyright](https://www.apra.gov.au/copyright)
covers material on APRA's own site. Check permission for APRA contributions
before redistributing this table. The fixture uses synthetic percentages.

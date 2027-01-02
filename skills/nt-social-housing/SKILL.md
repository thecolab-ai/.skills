---
name: nt-social-housing
description: "Look up published Northern Territory urban social housing wait estimates in years and application counts by region, bedroom size and general or priority list. No individual forecasts, eligibility, allocations or vacancy data."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Northern Territory Government"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://nt.gov.au/property/social-housing/apply-for-housing/apply-for-public-housing/waiting-list"
  thecolab.allowed_domains: "nt.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT urban social housing

Read the [NT Government's urban housing tables](https://nt.gov.au/property/social-housing/apply-for-housing/apply-for-public-housing/waiting-list).
Use the published snapshot date, source URL and UTC retrieval time. The NT
uses ACST (UTC+09:30) year-round. Today's figures are unknown.

```bash
python3 scripts/cli.py waits --region Darwin
python3 scripts/cli.py waits --region "Alice Springs" --json
python3 scripts/cli.py applications --region Katherine --json
```

- `waits` returns the published general and priority estimates **in years**
  for allocations managed by the department and community housing providers.
  Keep bands like `10+` as written. Actual waits vary with individual
  circumstances, demand and turnover. Do not predict a person's wait.
- `applications` counts general and priority applications to the department
  only. Direct applications to community housing providers are excluded.
  Keep the two lists separate. Each regional total covers its three bedroom
  categories. `meta.all_regions_totals` gives the published totals across
  all six regions even when filtered. It is omitted if the application
  table cannot be reconciled. Do not infer the number of people or available homes.

Filter by region name substring, ignoring case, or omit the filter for all six
urban regions. Waits label Darwin as Darwin/Casuarina. Applications use Darwin
region. Keep the published labels and avoid inferring identical boundaries.
The other rows are Palmerston, Katherine, Nhulunbuy, Tennant Creek and Alice
Springs. Neither command includes transfer lists, allocations or vacancy counts.

JSON contains `meta` with snapshot date (`latest_data`), units, regional counts
and coverage, plus `results` with General and Priority values for 1, 2 and
at least 3 bedrooms. Report `meta.skipped_count` and `meta.skipped` if
present. They identify incomplete rows in either table. Error exits include 2 for
invalid filters or no match, 4 blocked or throttled, 5 network failure and 6
changed or inconsistent tables. See [source notes](references/source-notes.md).

[NT Government copyright conditions](https://nt.gov.au/page/copyright-disclaimer-and-privacy)
restrict reproduction and reuse to permitted fair dealing (private study,
research, criticism or review), express Creative Commons licensing or permission.
No general commercial reuse licence was identified for the tables.

The NT Government’s robots.txt permits the public pages used here and excludes paths such as `/_media` and `/search`.

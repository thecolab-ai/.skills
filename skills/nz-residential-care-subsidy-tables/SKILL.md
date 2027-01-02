---
name: nz-residential-care-subsidy-tables
description: "New Zealand Residential Care Subsidy amounts from Work and Income (MSD), each with the date it applies from: how much a single person or couple can own (asset limit or threshold, with or without house and car), income from assets that is not counted, gifting limits, and the weekly personal and yearly clothing allowance a rest home resident keeps. Current amounts and earlier years. Not for what a rest home charges or the maximum contribution by region (use nz-rest-home-rates), and not for deciding who qualifies."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Ministry of Social Development"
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
  thecolab.source_url: "https://map.workandincome.govt.nz/map/deskfile/extra-help-information/residential-care-subsidy-tables/index.html"
  thecolab.allowed_domains: "map.workandincome.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Residential Care Subsidy tables

Reads the dated tables in [MAP, Work and Income's public policy manual](https://map.workandincome.govt.nz/map/deskfile/extra-help-information/residential-care-subsidy-tables/index.html).
Run from this skill directory.

```bash
python3 scripts/cli.py get all
python3 scripts/cli.py get asset-limits --json
python3 scripts/cli.py get asset-limits --match "couple one partner" --on 2025-12-01 --json
python3 scripts/cli.py get allowances
python3 scripts/cli.py history gifting --json
python3 scripts/cli.py tables
```

| Table | Holds | Goes back to |
|---|---|---|
| `asset-limits` | most a single person or couple can own | July 2005 |
| `income-exemptions` | yearly income from assets not counted | July 2005 |
| `allowances` | weekly personal allowance, yearly clothing allowance | April 1999 |
| `gifting` | yearly gifting, and gifts in recognition of care | July 1993 |

`get` gives the table that applies today. `--on` gives the one that applied on an earlier
day. `--match` keeps rows whose category holds every word given.

## Reporting the answer

- Say the `effective_from` date with every amount. The tables change on different days:
  allowances each April, the others usually each July.
- Give the whole category. "House and car exempt" and "not exempt" have very different limits.
- Read `measure` and `period`: weekly or yearly, before tax (gross) or after tax (net). The
  clothing allowance is a yearly sum. The two gifting limits are different rules.
- Quote `published`. `nzd` is the same figure as a number, or null when the source uses words.
- Do not say whether someone qualifies or what they would pay. Work and Income decides that.
- The public [Residential Care Subsidy page](https://www.workandincome.govt.nz/products/a-z-benefits/residential-care-subsidy.html)
  still showed the July 2025 income exemptions ($1,267, $2,534 and $3,801) on 30 December 2026.
  If someone quotes a different figure, give both with their dates and links.

`meta.partial` with `meta.failed`, skipped dates or `unread_tables` means something is missing. Exit codes:
2 bad input, no matching row or a day before the first table, 4 blocked or rate-limited,
5 unavailable, 6 page changed.

Reuse: [CC BY 4.0](https://www.workandincome.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html),
attribute the Ministry of Social Development. Layout details are in [source notes](references/source-notes.md).

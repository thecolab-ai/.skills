---
name: nz-special-needs-grant-limits
description: "The most Work and Income (WINZ/MSD) publishes for a Special Needs Grant: food grants, emergency dental, bedding, doctor and prescription costs, travel to treatment, driver licence and ID fees, plus the income and cash asset limits, stand-down and re-establishment grants, and Civil Defence Payment rates after a flood or evacuation. Gives the amount, the 26, 52 or 104-week period, whether it is paid back, and its date. Not for weekly benefit rates (use winz-rates-nz), applying, or deciding what one person can get."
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
  thecolab.source_url: "https://map.workandincome.govt.nz/map/deskfile/extra-help-information/special-needs-grant-tables/index.html"
  thecolab.allowed_domains: "map.workandincome.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Special Needs Grant limits

Reads the dated tables in [MAP, Work and Income's public policy manual](https://map.workandincome.govt.nz/map/deskfile/extra-help-information/special-needs-grant-tables/index.html).
Run from this skill directory.

```bash
python3 scripts/cli.py get emergency --match food --json
python3 scripts/cli.py get emergency --match dental
python3 scripts/cli.py get all --match travel --json
python3 scripts/cli.py get income-limits
python3 scripts/cli.py get asset-limits --json
python3 scripts/cli.py get civil-defence --match "not billeted sole"
python3 scripts/cli.py get emergency --match bedding --on 2020-06-01 --json
python3 scripts/cli.py history emergency
python3 scripts/cli.py tables
```

| Table | Holds |
|---|---|
| `emergency` | food, dental, bedding, medical, travel, ID, driver licence, water tank refill and more |
| `income-limits`, `asset-limits` | weekly income before tax and cash assets, by family type |
| `stand-down` | help while waiting for a first benefit payment |
| `re-establishment` | refugees, family violence, leaving hospital or prison, leaving care |
| `benefit-transfer` | moving from a benefit to New Zealand Superannuation |
| `rural` | special assistance to the rural sector |
| `civil-defence` | evacuee accommodation, lost livelihood, food, clothing and bedding |

`get` gives the table that applies today and `--on` the one for an earlier day. `--match`
keeps rows whose heading or category holds every word. Use one plain word, such as `dental`.
If nothing matches, the error lists the categories. Try `other` for "Other emergency grants".

## Reporting the answer

- Give the amount with its `period` and `status` (recoverable means it must be paid back).
  "$200" for food means the most in a 26-week period, not a weekly payment.
- Give each table's `effective_from`. The emergency table has applied since October 2023,
  while income, asset and Civil Defence figures change each April. `page_modified` is only the last edit.
- Pass on the `conditions` and group `notes`. Limits can be exceeded only in exceptional circumstances.
- For food, also read `asset-limits`: people applying for food must have no cash assets.
- People leaving care have their own income limit, shown as a separate group.
- Quote `published`. `nzd` is null when the source uses words or two figures, such as
  "$261.00 plus $130.50 for each dependent child". Do not add those up.
- These are maximums. Do not say whether someone qualifies or how much is left to them.

`meta.partial` with `meta.failed`, skipped dates or `unread_tables` means something is missing. Exit codes:
2 bad input, no matching row or a day before the first table, 4 blocked or rate-limited,
5 unavailable, 6 page changed.

Reuse: [CC BY 4.0](https://www.workandincome.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html),
attribute the Ministry of Social Development. Layout details are in [source notes](references/source-notes.md).

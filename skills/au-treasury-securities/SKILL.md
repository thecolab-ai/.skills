---
name: au-treasury-securities
description: "Australian Government Treasury Bonds, Treasury Indexed Bonds and Treasury Notes on issue in AOFM’s weekly tables. Look up ISIN, maturity date, bond coupon and face value outstanding. No prices, yields or investment advice."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Office of Financial Management"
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
  thecolab.source_url: "https://www.aofm.gov.au/securities/treasury-bonds"
  thecolab.allowed_domains: "www.aofm.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Government securities on issue

Use Python 3.10+ and Australia/Sydney time zone data from the repository root.
Choose one security type. Omit `--isin` to read every line in that table or
supply an exact Australian ISIN, ignoring case.

```bash
python3 skills/au-treasury-securities/scripts/cli.py bonds --isin AU3TB0000291 --json
python3 skills/au-treasury-securities/scripts/cli.py indexed --isin AU0000XCLWV6
python3 skills/au-treasury-securities/scripts/cli.py notes --json
```

- [Treasury Bonds](https://www.aofm.gov.au/securities/treasury-bonds) carry
  a fixed annual coupon paid semi-annually.
- [Treasury Indexed Bonds](https://www.aofm.gov.au/securities/treasury-indexed-bonds)
  pay a fixed rate quarterly on CPI-adjusted capital.
- [Treasury Notes](https://www.aofm.gov.au/securities/treasury-notes) are
  discount securities. Coupon and term sheet URL are null for notes.

Report the ISIN, maturity date, outstanding face value in **AUD millions**,
coupon percentage per annum when present, basis and source. These tables
supply neither current market prices nor yields. Never calculate returns.

Use the weekly on-issue date in `meta.latest_data`. Amounts may change or
the security may mature after that date. Flag snapshots older than 14 days
as potentially stale. Dates have no time of day. Retrieval is UTC.
One GET per lookup, no paging. `returned` counts matches and `total` counts
lines in the selected table. See [source notes](references/source-notes.md).

© Commonwealth of Australia. Credit the Australian Office of Financial
Management and identify filtering and reformatting. [AOFM copyright](https://www.aofm.gov.au/copyright)
applies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except
for the Commonwealth Coat of Arms, AOFM logo, trademarks and third-party
material. Do not imply Commonwealth endorsement.

---
name: nz-gas-market
description: "NZ natural gas figures from the Gas Industry Company: daily output of each Taranaki gas field, daily gas used by Methanex, power stations and other big users since 2018, gas held in the Ahuroa store, and customers gained and lost by gas retailers by region. Use for 'is NZ running out of gas', 'how much gas is Methanex using', 'which gas retailers are losing customers'. No household prices, reserves, LPG or forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Gas Industry Company"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.gasindustry.co.nz/data/resources/gas-production-and-consumption/"
  thecolab.allowed_domains: "weblink.blob.core.windows.net,www.gasindustry.co.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ gas market

Daily natural gas output, big users, storage and retailer switching, from the Gas
Industry Company's public workbooks. No key. Standard library only.

```bash
python3 skills/nz-gas-market/scripts/cli.py production
python3 skills/nz-gas-market/scripts/cli.py production --by year --limit 200 --json
python3 skills/nz-gas-market/scripts/cli.py production --field Pohokura --from 2026-12-01
python3 skills/nz-gas-market/scripts/cli.py users --name Methanex --by month --from 2025-01-01
python3 skills/nz-gas-market/scripts/cli.py storage --from 2026-12-01 --json
python3 skills/nz-gas-market/scripts/cli.py retailers
python3 skills/nz-gas-market/scripts/cli.py retailers --region Wellington --from 2026-06-01
```

With no dates, each command returns the newest day or month. `--by month` and
`--by year` average all years from 2018 unless `--from` or `--to` narrows them.

## Reading the answer

- For "is NZ running out of gas", show `production --by year` and say what it is:
  falling output from listed fields. It is not a reserves figure or a forecast.
- `Total of listed fields` is not all NZ production. Some gas moves through private
  pipelines, and the publisher is not confident in its Kapuni figure.
- `Total of users shown` covers large sites on the main pipelines. Homes,
  businesses and smaller factories are not in it.
- A year or month with few `days` is a part period. Compare the daily average, not
  the total.
- `days_in_range` is how many days were asked for in that period. If `days` is lower,
  figures are missing or not published yet: say so, and repeat any `INCOMPLETE` line
  in `meta.warnings`.
- A total is added up day by day and leaves out any day when a listed name is blank.
  Never add averages of rows with different `days`.
- Flows are terajoules a day. The production workbook does not print its unit.
- `storage`: `closing_tj` is gas in the Ahuroa store. `cushion_gas_tj` is listed
  separately by the source.
- `retailers`: customers who switched. People who stop using gas are not counted.
  Brand mergers look like switches: Frank Energy to Genesis (March 2025) and
  MegaTEL to Nova (April 2026). `customers_nz` and `share_percent` are national.
- A null is a cell the source left blank, not a zero.
- `--limit` keeps the newest rows (default 120); check `meta.complete`.

## Limits

- Gas reserves and planned outages are published only as Power BI charts and are
  not covered. LPG, prices and household plans are not covered either.
- Terms: free to reproduce if accurate, not misleading, and acknowledged to Gas
  Industry Company
  (<https://www.gasindustry.co.nz/secondary-nav/terms-and-conditions/>).

Exit codes: 2 unknown name or range, 4 blocked, 5 source down, 6 source changed.
See [references/source-notes.md](references/source-notes.md). Check with
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).

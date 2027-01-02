---
name: nz-ets-prices
description: "New Zealand carbon price: what one New Zealand Unit (NZU, the ETS carbon credit) traded for on a date, the latest recorded secondary-market price, monthly average prices and individual emsTradepoint trades since 2021. Prices in NZ dollars from May 2010, published with a lag of days to weeks. No live quotes, forecasts, government auction results or other countries' carbon prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "finance"
  thecolab.source_owner: "Theecanmole (NZU price datasets)"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://github.com/theecanmole/nzu"
  thecolab.allowed_domains: "raw.githubusercontent.com,github.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ carbon (NZU) prices

Look up recorded secondary-market prices of the New Zealand Unit (NZU), the carbon credit of the NZ Emissions
Trading Scheme. The data is [Theecanmole's public dataset](https://github.com/theecanmole/nzu), kept by a volunteer.
It is not an official price and not a live quote.

```bash
python3 skills/nz-ets-prices/scripts/cli.py latest --json
python3 skills/nz-ets-prices/scripts/cli.py on 2020-03-26
python3 skills/nz-ets-prices/scripts/cli.py history --from 2026-11-01 --to 2026-12-31 --json
python3 skills/nz-ets-prices/scripts/cli.py monthly --from 2026-01-01
python3 skills/nz-ets-prices/scripts/cli.py trades --from 2026-12-01 --limit 10 --json
```

- `latest` gives the newest recorded price and its age in days (`days_since_latest`).
- `on DATE` gives that day's price. When none was recorded it gives the nearest recorded dates on each side and sets
  `exact_match` to false.
- `history` lists recorded prices, `monthly` the published monthly means, `trades` individual emsTradepoint trades with
  quantity, product and delivery date (`--product "CP-NZU"` keeps one product).
- Lists return the newest 60 records. `--limit N` changes that. `total`, `returned` and `truncated` say what was cut.

## Reporting

- Always give the record's own date with the price, in NZ dollars per NZU (one NZU stands for one tonne of CO2 equivalent).
  Never call an old record "today's price". New records arrive days or weeks late.
- Dates between records are gaps. Do not estimate a price for them.
- The newest monthly mean may cover only part of its month.
- An empty list means no record in that period, not that no units traded.
- If `partial` is true, name the rows in `skipped`.

Not covered: government auction results and price floors, forecasts, other countries' units, holdings or surrenders.

The datasets are released under the
[Public Domain Dedication and Licence 1.0](https://github.com/theecanmole/nzu/blob/master/Licence.txt).

Exit codes: 2 bad input, 4 blocked or rate limited, 5 network failure, 6 the source changed. An error never means "no price".

`scripts/source.py` fetches and reads the files and `scripts/provenance.py` builds the output. `scripts/test_contract.py`
runs offline, using `scripts/offline.py`, and `scripts/smoke_test.py` also checks the live files. See
[source notes](references/source-notes.md).

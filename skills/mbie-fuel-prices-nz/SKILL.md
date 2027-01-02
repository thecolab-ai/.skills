---
name: mbie-fuel-prices-nz
description: "What makes up the NZ petrol and diesel price, week by week since April 2004: importer cost, fuel company margin, tax, ETS and GST in cents per litre, from MBIE. Use for 'how much of petrol is tax', 'are fuel companies taking bigger margins', 'what did diesel cost in 2008', and for how many days of petrol, diesel and jet fuel NZ has in stock. National averages only; for today's pump prices use gaspy-nz or fuelclock-nz."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Ministry of Business, Innovation and Employment"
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
  thecolab.source_url: "https://www.mbie.govt.nz/building-and-energy/energy-and-natural-resources/energy-statistics-and-modelling/energy-statistics/weekly-fuel-price-monitoring"
  thecolab.allowed_domains: "www.mbie.govt.nz,catalogue.data.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# MBIE fuel prices

MBIE's weekly national fuel prices, split into their parts, and how many days of
fuel New Zealand holds. No key. Standard library only.

```bash
python3 skills/mbie-fuel-prices-nz/scripts/cli.py latest
python3 skills/mbie-fuel-prices-nz/scripts/cli.py breakdown --date 2008-07-20 --fuel diesel --json
python3 skills/mbie-fuel-prices-nz/scripts/cli.py history --fuel petrol --variable margin --by year
python3 skills/mbie-fuel-prices-nz/scripts/cli.py history --fuel diesel --from 2026-01-01 --json
python3 skills/mbie-fuel-prices-nz/scripts/cli.py stocks
```

Fuels: `petrol` (regular 91), `premium` (95), `diesel`; `stocks` has `petrol`,
`diesel` and `jet`. `--variable`: `price`, `board-price`, `importer-cost`,
`margin`, `margin-trend`, `tax`, `ets`, `gst`, `price-before-tax`.

## Reading the answer

- Prices are New Zealand cents per litre, a national weekly average including
  GST. They are not pump prices: use `gaspy-nz` or `fuelclock-nz` for those.
- State the week. Recent weeks are `Provisional` and MBIE revises them.
- `importer_margin` is what remains for fuel companies and stations after fuel
  cost and tax. It is not profit. MBIE also publishes `margin-trend`, a smoothed
  version, because single weeks jump around and can be negative.
- `taxes_ets_gst_percent` is fuel taxes, the emissions charge and GST as a share
  of the price. Diesel's tax is low because diesel vehicles pay road user charges
  separately.
- `difference` is normally 0. Before 2010 MBIE's published margin does not
  exactly fill the gap; the leftover is shown, not hidden.
- MBIE changed its margin method on 23 September 2026 after pausing the figure
  from March to July 2026. Take care comparing margins across those dates.
- `stocks` counts days of supply in the country and on ships.
- `history` keeps the newest 60 rows unless `--limit` is higher; check
  `meta.complete`. `meta.stale_warning` appears if the data is over 21 days old.

## Limits

- `stocks` comes from data.govt.nz, which blocks many overseas networks. That is
  reported as an error, never as zero stock.
- Licence: CC BY 4.0 on both data.govt.nz records. Attribute to MBIE.

Exit codes: 2 bad input, 4 blocked, 5 source down, 6 source changed. See
[references/source-notes.md](references/source-notes.md). Check with
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).

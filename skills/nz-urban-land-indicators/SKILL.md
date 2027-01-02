---
name: nz-urban-land-indicators
description: "What newly built homes sell for per square metre in each New Zealand council area, what they cost to build per square metre, and the government's published price-cost ratio, by houses, units and apartments, yearly from 2002. Also how much more land is worth just inside town than just outside it (rural-urban differential) in 24 larger council areas. Use for 'new build price per square metre in Queenstown', 'construction cost per m2 in Christchurch' or 'is land pushing up house prices in Tauranga'. Not a building quote, the price of one property, all house sales (nz-house-prices), sections for sale, or zoning rules."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "housing"
  thecolab.source_owner: "Ministry for Cities, Environment, Regions and Transport"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.hud.govt.nz/stats-and-insights/urban-land-dashboard/data-download"
  thecolab.allowed_domains: "www.hud.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Urban Land Indicators

Figures from the housing ministry's Urban Land Dashboard download.

## Commands

```bash
# Sale price and construction cost per square metre of recently built homes, and their ratio
python3 skills/nz-urban-land-indicators/scripts/cli.py new-builds --area Queenstown --json
python3 skills/nz-urban-land-indicators/scripts/cli.py new-builds --area Christchurch --area Selwyn --type houses --from 2020 --json
python3 skills/nz-urban-land-indicators/scripts/cli.py new-builds --all --type total --json
# How much more land is worth just inside town than just outside it
python3 skills/nz-urban-land-indicators/scripts/cli.py rural-urban --area Tauranga --from 2014 --json
python3 skills/nz-urban-land-indicators/scripts/cli.py rural-urban --all --json
```

`--from` and `--to` take years; without them you get the newest figure. `--type` is `houses`, `units`, `apartments` or `total`. `new-builds` defaults to New Zealand. `rural-urban` has 24 larger council areas and no national figure.

## Reading the answers

- **New builds are homes sold within 5 years of being built.** Prices are averages per square metre of floor, not the price of any one home. Most homes sold are older; use `nz-house-prices` for those.
- **Construction cost is not a quote.** It is the building consent value plus 30%, averaged over the area.
- `price_cost_ratio` 1.59 means new homes sold for 1.59 times what they cost to build. The rest is mostly land. The ministry says to take care when comparing cities.
- `rural_urban_ratio` 3.4 means land just inside town was worth about 3.4 times land just outside. The difference is dollars per square metre, and is below zero where rural land was worth more.
- **Always give the date.** New-build figures cover the year ending 30 June and come out about a year later. Land differences follow council valuations, so they can be three years old, and councils differ.
- Pass on `quality_flag` when it isn't null, and any warning that starts `STALE` or `INCOMPLETE`.
- `null` means not published. Many councils have no units or apartments.

With `--json`, errors are JSON on stdout. Exit codes: 2 invalid or unknown input, 4 blocked, 5 source unavailable, 6 source format changed.

## Terms

[CC BY 4.0](https://www.mcert.govt.nz/copyright/), except third-party material. Credit the Ministry for Cities, Environment, Regions and Transport.

## Resources

- `scripts/cli.py` - commands; `scripts/xlsx.py` - Excel reader; `scripts/periods.py` - areas and dates; `scripts/core.py` - fetching, errors and output; `scripts/provenance.py` - result envelope
- `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` - definitions, the file and traps

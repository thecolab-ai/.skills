---
name: nz-vehicle-register
description: "Count the vehicles on New Zealand's roads from the national Motor Vehicle Register: how many of a make, model, year or fuel type (electric, hybrid, diesel) are registered, nationally or in one council area, and which new or used cars were registered most this month or year. Also road user charges bought (km and dollars), driver licence holders, and learner, restricted and full licence test pass rates by region. Totals only: no plate, VIN, owner or single-vehicle lookups, and no crash, price or travel-distance data."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "NZ Transport Agency Waka Kotahi"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://opendata-nzta.opendata.arcgis.com/"
  thecolab.allowed_domains: "opendata-nzta.opendata.arcgis.com,www.arcgis.com,services.arcgis.com"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ vehicle register totals

`scripts/cli.py` asks NZTA's open data service for totals. It never asks for rows,
so it cannot return a plate, VIN, engine number, owner or single vehicle.

## Commands

```bash
python3 scripts/cli.py fleet --make Nissan --model Leaf --council Taupō --json
python3 scripts/cli.py fleet --fuel electric --by council --top 10 --json
python3 scripts/cli.py registrations --year 2026 --import-status new --type car --by make,model --top 10 --json
python3 scripts/cli.py ruc --year 2026 --month november --fuel electric --json
python3 scripts/cli.py licences --by region --json
python3 scripts/cli.py pass-rates --region Waikato --test restricted --json
python3 scripts/cli.py sources --json
```

| Command | Answers | Updated |
|---|---|---|
| `fleet` | Vehicles on the register now | Monthly |
| `registrations` | First NZ registrations in a year or month | Monthly |
| `ruc` | Road user charges bought: km, licences, dollars | Monthly |
| `licences` | Driver licence holders by region, stage and age | Yearly |
| `pass-rates` | Licence tests sat and passed | Not stated |
| `sources` | Each dataset's newest data, licence and page | |

`fleet` and `registrations` filter by `--make`, `--model`, `--vehicle-year`,
`--fuel`, `--council`, `--type` and `--import-status` (new or used). Group any
command with `--by FIELD` or `--by FIELD,FIELD`; `--help` lists the fields.
Unknown values are errors that list what the source has.

**Speed:** a filter nobody has used lately makes the server scan six million
rows, about 30 seconds and sometimes a minute. If it times out, try again once:
the server keeps finished answers.

## Read the answer correctly

- **Date:** `meta.latest_data` is the newest month in the data. Give it with the number.
- **Not all are cars.** The register includes trailers, caravans and tractors. Use `--type car`.
- **On the register is not the same as licensed.** It includes vehicles whose rego has lapsed.
- **Hybrids have several codes.** `--fuel hybrid` covers the non-plug-in codes and
  `--fuel plug-in-hybrid` the plug-in ones. `--fuel electric` is battery only.
- **Registrations are not sales.** Scrapped and exported vehicles drop off, so older years are undercounts.
- **RUC is distance bought**, not driven, and past months change with refunds.
- **Licence holders:** someone with a car and a motorcycle licence is in both classes. Never add them.
- **Small groups:** a breakdown leaves out groups of fewer than five vehicles, so no
  row can describe one vehicle. `meta.vehicles_not_in_rows` counts what is missing.
- `meta.truncated` means more groups exist; raise `--top` (maximum 500).

## Not covered

Plate or VIN checks, ownership, crashes (`nzta-crash-data-nz`), traffic counts
(`nz-traffic-counts`), and yearly kilometres travelled or fleet history
(`mot-fleet-statistics-nz`, whose source is blocked at present).

## Licence

All four datasets are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/):
credit NZ Transport Agency Waka Kotahi. See `references/source-notes.md` for item
pages, field meanings and limits. Tests: `scripts/test_contract.py` (offline) and
`scripts/smoke_test.py` (live).

---
name: nz-forestry
description: "New Zealand forestry figures from official sources: how much pine or other plantation forest is planted in a district and how old it is, how much wood is harvested each year, log and sawn timber exports by country or port, and the default carbon stock tables (tonnes of CO2 per hectare by forest age and region) in Schedule 4 of the Climate Change (Forestry) Regulations 2022. Does not work out carbon credits, NZUs or dollars, judge ETS eligibility, map a forest, or give log prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Ministry for Primary Industries"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.canopy.govt.nz/resources-and-insights/"
  thecolab.allowed_domains: "www.canopy.govt.nz,www.legislation.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ forestry

Run `scripts/cli.py`. Add `--json` for full records with sources.

```bash
python3 scripts/cli.py area                                        # planted forest by region
python3 scripts/cli.py area "Gisborne District" --species radiata   # one district, with age classes
python3 scripts/cli.py harvest --years 10                          # national harvest
python3 scripts/cli.py harvest --region "Otago"                    # one wood supply region
python3 scripts/cli.py exports --name China --quarters 4           # log exports to one country
python3 scripts/cli.py exports --product sawn-timber --by port     # timber exports by port
python3 scripts/cli.py carbon --forest radiata --region Gis --age 16   # one row of the carbon table
python3 scripts/cli.py carbon --forest indigenous                  # every age from 0 to 50
```

## Reading the answer

- **Area** is net stocked plantation forest in hectares, as at 1 April of the edition year. `--edition 2022` reads an older edition (2021 onward). `withheld_age_classes` lists cells the source prints as "C" instead of a figure. They are not zero.
- **Harvest** is an estimate in thousand cubic metres, for years ending 31 March. Regions are rounded.
- **Exports** give cubic metres and thousand NZ dollars, free on board. The newest quarter is provisional. Do not present export value per cubic metre as a price a grower would get.
- **Regions differ by command.** `area` and `harvest` use wood supply regions. `carbon` uses the regulation's own regions, based on 1989 district boundaries.

## Carbon tables

Give the row as printed: forest type, `region_code`, age, value, unit and `as_at` date. Radiata needs a region. The other four forest types have one national table. `--residual` gives wood and roots left after clearing.

- The value is total stock per hectare at that age, not a yearly amount and not credits.
- Do not multiply it into units or dollars, or say whether land qualifies for the Emissions Trading Scheme. Send those questions to MPI or a forestry adviser.
- `data_from: bundled copy` means the legislation website refused this network. Say so, and give the `as_at` date and link.

Terms: MPI data is CC BY 4.0 unless stated otherwise. New Zealand regulations carry no copyright. See [source notes](references/source-notes.md). The dated copy of the tables is `references/schedule-4.json`. Tests: `scripts/test_contract.py` and `scripts/smoke_test.py`.

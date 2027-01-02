---
name: nz-forest-carbon-removals
description: "How much carbon New Zealand's forests soak up each year and how much deforestation gives off, in million tonnes of CO2-e: the measured national figures behind the climate targets (2020 or 2021 on), the greenhouse gas inventory land-use total since 1990, and Government projections to 2030. Use for 'how much CO2 did NZ forests remove last year', 'emissions from deforestation in NZ'. National totals only: not one forest or region, not carbon credits (NZUs) earned, not hectares planted (nz-forest-planting-survey), not harvest or log exports (nz-forestry)."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Climate Change Commission (NZ)"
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
  thecolab.source_url: "https://www.climatecommission.govt.nz/upcoming-work/emissions-reduction-monitoring-reports/"
  thecolab.allowed_domains: "www.climatecommission.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Forest carbon removals and deforestation emissions

Reads the data file behind the Climate Change Commission's newest [emissions reduction monitoring report](https://www.climatecommission.govt.nz/upcoming-work/emissions-reduction-monitoring-reports/), published each July.

```bash
python3 scripts/cli.py removals
python3 scripts/cli.py removals --flow net --from 2020 --projections
python3 scripts/cli.py removals --flow deforestation --from 2021 --json
python3 scripts/cli.py removals --flow inventory --from 1990 --to 2024
```

With no years, `removals` gives the newest measured year. Use `--year`, or `--from` and `--to`, for others.

| `--flow` | What it is | Measured |
|---|---|---|
| `net` | Forests counted towards the emissions targets: the next two rows together | 2020 on |
| `planting` | Afforestation and reforestation, target accounting | 2021 on |
| `deforestation` | Land ceasing to be forest, target accounting | 2021 on |
| `inventory` | All land use, land-use change and forestry (LULUCF) in the national inventory | 1990 on |

## Reading the answer

- **Negative means carbon taken out of the air.** Positive means emissions. `direction` says which.
- `net` and `inventory` answer different questions and differ by a factor of about three (-7.1 against -21.0 MtCO2e for 2024). Target accounting is what counts towards emissions budgets. The inventory figure covers all land use. Say which one you quote, and never add them.
- `basis` is `measured` or `projected`. Projections are the Government's and appear only with `--projections`.
- `latest_data` is the newest measured calendar year for the selected flow or flows. The inventory runs about 18 months behind, so "last year" is usually not available yet. Say so.
- Quote the unit as printed. The source uses MtCO2 for some rows and MtCO2e for others.
- `partial` true means a requested table or some values could not be read: `skipped` names it.
- These are national accounting figures. They do not give NZUs, a dollar value or a figure for one property.

Credit the Climate Change Commission, [CC BY 4.0](https://www.climatecommission.govt.nz/copyright/).

Checks: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`. Table locations and a labelling error in the source are in [references/source-notes.md](references/source-notes.md).

---
name: nz-regional-process-heat
description: "Look up how much coal, gas, diesel, LPG, biomass or geothermal energy large New Zealand sites use for process heat, by region and sector, from EECA's Regional Heat Demand Database. Answers how many boilers and sites there are, yearly fuel use in GWh and installed capacity in MW for sectors such as dairy, meat, food, wood, schools, hospitals and greenhouses in a region such as Canterbury or Waikato. Data was collected in 2021 to 2023, not live. Does not name sites or companies, or cover homes, vehicles, electricity use, emissions or sites under 500 kW."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Energy Efficiency and Conservation Authority (EECA)"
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
  thecolab.source_url: "https://www.eeca.govt.nz/insights/data-tools/regional-heat-demand-database/"
  thecolab.allowed_domains: "www.eeca.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---
# Regional process heat

EECA's [Regional Heat Demand Database](https://www.eeca.govt.nz/insights/data-tools/regional-heat-demand-database/): larger sites that burn fuel for heat, added up by region and sector.

```bash
python3 skills/nz-regional-process-heat/scripts/cli.py find --region Canterbury --sector dairy --json
python3 skills/nz-regional-process-heat/scripts/cli.py find --fuel coal --sector education --json
python3 skills/nz-regional-process-heat/scripts/cli.py find --region Otago --json
python3 skills/nz-regional-process-heat/scripts/cli.py labels --json
```

- `--region`, `--sector` and `--fuel` take a published label, the start of one, or a part found in only one. An unknown or unclear one is an error that lists the choices. `labels` gives them all.
- Nelson, Marlborough and Tasman are one region.

## Reading the answer

- **Always give the age of the data.** `meta.data_collected` has EECA's words: South Island 2021 and 2022, North Island 2022 and 2023. `meta.latest_data` is only the release date, August 2024. Boilers may have closed or changed fuel since.
- `sites` and `boilers` can be `≤2`. EECA hides small counts so that sites cannot be identified. Repeat it as it stands and do not guess the site.
- `fuel_demand_gwh_per_year` is fuel burned in a year, used as a stand-in for heat. `installed_capacity_mw` is the size of the equipment.
- With `--fuel`, only that fuel is shown under `fuels`. `sites`, `boilers` and the two totals still cover every fuel in that region and sector.
- A fuel can have demand with a capacity of 0, or the reverse. That is how EECA publishes it.
- An empty `results` means no readable record matched all filters. A fuel filter excludes rows where its demand and capacity are both zero. Check `meta.partial` before reporting an absence. It covers only sites that used fossil fuel and had at least 500 kW of equipment, so do not say there were none.
- The skill does not add rows together. If you do, say that it is your own sum.
- `meta.partial: true` means the rows in `meta.skipped` could not be read.

The data is under [Creative Commons Attribution 4.0 New Zealand](https://www.eeca.govt.nz/insights/data-tools/regional-heat-demand-database/). Credit EECA.

See [source notes](references/source-notes.md) for the file read by `scripts/cli.py`.

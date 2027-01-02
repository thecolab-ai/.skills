---
name: nz-energy-end-use
description: "Look up how much energy New Zealand used each year, by sector, fuel, technology and end use, from EECA's Energy End Use Database (national estimates in terajoules, 2017 onward). Answers how much electricity homes used for heat pumps, hot water or lighting, how much coal, gas or diesel an industry such as dairy manufacturing burned in boilers, and how much electricity electric cars, vans, buses and trucks used. Does not cover live demand, power prices, generation, outages, regions, single households or public charger sessions."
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
  thecolab.source_url: "https://www.eeca.govt.nz/insights/data-tools/energy-end-use-database/"
  thecolab.allowed_domains: "www.eeca.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand energy end use

EECA's [Energy End Use Database](https://www.eeca.govt.nz/insights/data-tools/energy-end-use-database/): one figure a year for each mix of sector, fuel, technology and end use.

```bash
python3 skills/nz-energy-end-use/scripts/cli.py labels --json
python3 skills/nz-energy-end-use/scripts/cli.py use --sector residential --technology "heat pump (for heating)" --json
python3 skills/nz-energy-end-use/scripts/cli.py use --sector "dairy product manufacturing" --fuel coal --year all --json
python3 skills/nz-energy-end-use/scripts/cli.py electric-vehicles --year 2024 --json
```

- `use` takes `--sector`, `--fuel`, `--technology`, `--end-use`, `--transport` and the wider `--sector-group`, `--fuel-group`, `--technology-group`, `--end-use-group`. Give a published label, or a part that fits only one. An unknown or ambiguous label is an error that lists the choices.
- `electric-vehicles` is road transport run on electricity, split by vehicle class into battery and plug-in hybrid.
- `--year` is a published year or `all`. The default is the latest year in the file, not the current year.
- `--limit` and `--offset` page the rows. Check `meta.truncated`.

## Reading the answer

- `energy_tj` is in terajoules, as published. `period_end` is the end of the year it covers.
- `null` means the file says `NULL`: EECA gives no figure or no label. Never report it as zero. An empty `results` means the file has no such row, which is also not a zero.
- `meta.totals_by_year` adds up every matching row, even when the rows are paged. It is this tool's sum. Say so, and mention `rows_without_a_figure`. It is null when part of the file could not be read.
- Some energy is not split any further: the rows with a null `sector` or `technology`, and the sector "Industrial - Unallocated". A narrower filter leaves them out.
- These are modelled estimates, published well after the year ends. Quote `meta.edition`, `meta.released` and `meta.latest_data`.
- `meta.partial: true` means the rows named in `meta.skipped` were unreadable.

Licence: the page states Creative Commons Attribution 4.0 New Zealand. Credit EECA.

See [source notes](references/source-notes.md) for the file and its traps.

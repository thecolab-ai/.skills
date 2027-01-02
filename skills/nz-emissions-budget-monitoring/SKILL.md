---
name: nz-emissions-budget-monitoring
description: "New Zealand's emissions budgets and how emissions compare with them, from the Climate Change Commission's yearly monitoring report: the budget for 2022-2025, 2026-2030 and 2031-2035, measured and projected gross and net emissions, over 100 progress indicators (EV share, renewable electricity, coal use, herd size, trees planted) and quarterly emissions by sector and gas. Use for 'what is NZ's emissions budget', 'NZ net emissions last year', 'emissions by sector this quarter'. Not the full greenhouse gas inventory, not a verdict on whether NZ is on track, not carbon prices or NZUs, not one company or region. For forests alone use nz-forest-carbon-removals."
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

# Emissions budgets and progress figures

Reads the data file behind the Climate Change Commission's newest [emissions reduction monitoring report](https://www.climatecommission.govt.nz/upcoming-work/emissions-reduction-monitoring-reports/), published each July, and the Stats NZ quarterly emissions file on the same page.

```bash
python3 scripts/cli.py budgets
python3 scripts/cli.py list aviation
python3 scripts/cli.py series "net emissions" --figure 2.7 --from 2022 --to 2030
python3 scripts/cli.py series renewables --kind measured --from 2023 --json
python3 scripts/cli.py quarterly --sector energy --last 4
python3 scripts/cli.py quarterly --sector agriculture --gas methane
```

- `budgets`: each budget period, with the level the Government set and the level the Commission recommended.
- `list [words]`: the figures, indicators and series there are. Start here when unsure of the wording.
- `series <words>`: values. Every word must appear in the figure title, indicator, series name or unit. Narrow with `--figure`, `--kind`, `--from` and `--to`.
- `quarterly`: Stats NZ emissions by sector (energy, industrial processes, agriculture, waste) and gas. `--gas all` lists every gas.

## Reading the answer

- **Budgets are yearly averages** in MtCO2e and limit *net* emissions. Compare them with net, not gross. Do not present them as period totals.
- `kind` comes from the row's own label: `measured`, `provisional`, `projected`, `intended`, `budget-or-target` or `unstated`. Always say when a value is projected. A projected series often starts by repeating measured years.
- **Quote the figure number.** Figures 2.4 and 2.7 give different measured gross emissions for the same year (75.8 and 76.7 MtCO2e for 2024). `warnings` says when that happens.
- `stored_as_fraction` true means 0.08 stands for 8%. The text output shows percentages. JSON keeps the source's number.
- `unit` null means the source gives none. Say so. Do not supply one.
- `skipped` names rows left out because their label contradicts their content, such as a "Measured" row running to 2030. `partial` is then true. It also flags unreadable cells. Quarterly limits count published quarters even where a value is missing.
- Annual emissions run about 18 months behind. For something newer use `quarterly`, but those are **estimates, not the official inventory**. They leave out forestry and land use, and are not seasonally adjusted. In text, `P` marks a provisional quarter.
- The quarterly file is the copy attached to the report. Stats NZ usually has newer quarters by December, and `warnings` says when this is likely.
- The report's risk ratings and commentary are not returned. Link to `report_url` for them.

Credit the Climate Change Commission, [CC BY 4.0](https://www.climatecommission.govt.nz/copyright/), and for `quarterly` also Stats NZ, [CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/). See the quarterly workbook’s Conditions of Supply.

Checks: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`. Known errors in the source are listed in [references/source-notes.md](references/source-notes.md).

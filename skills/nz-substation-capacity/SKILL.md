---
name: nz-substation-capacity
description: "How much spare capacity New Zealand's local electricity substations have, in MVA: peak load, installed capacity, spare capacity now and forecast for 5 and 10 years, and whether the lines company expects a capacity or security constraint, its cause, the planned fix and progress. About 750 zone substations of 27 lines companies (Vector, Powerco, Orion, Aurora, Unison, Wellington Electricity and more), from Commerce Commission disclosures. Use for 'how much spare capacity does Clandeboye substation have', 'which Powerco substations are constrained', 'is my substation full'. Search by substation or company name, not address. Not a connection approval, live load, power cuts, Transpower grid exit points or street transformers."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Commerce Commission"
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
  thecolab.source_url: "https://www.comcom.govt.nz/regulated-industries/electricity-lines/electricity-distributor-performance-and-data/information-disclosed-by-electricity-distributors/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ substation capacity

How full the lines companies' zone substations are, and which ones they expect to run out of room. A zone
substation feeds a suburb or district; about 750 are listed. No key. Standard library only.

```bash
python3 skills/nz-substation-capacity/scripts/cli.py substation Clandeboye
python3 skills/nz-substation-capacity/scripts/cli.py substation Fernhill --company Aurora --json
python3 skills/nz-substation-capacity/scripts/cli.py list --company Powerco --constrained now
python3 skills/nz-substation-capacity/scripts/cli.py list --company Orion --min-available 20
python3 skills/nz-substation-capacity/scripts/cli.py list --constrained forecast --json --limit 20
python3 skills/nz-substation-capacity/scripts/cli.py companies
```

Search by substation name or company. An address or postcode cannot be searched: ask the lines company which
substation feeds a site, or look at the Commission's
[zone substation map](https://www.comcom.govt.nz/regulated-industries/electricity-lines/electricity-distributor-performance-and-data/zone-substation-map-for-electricity-distributors/).
Some names are used by two companies; every match is returned.

## Reading the answer

Capacity and load are in MVA (megavolt-amperes). Converting to MW requires the power factor.

- `peak_load_mva`: the highest load expected in the year. `installed_capacity_mva`: what the substation can carry. For an
  `N-1` substation that is what is left after its largest item fails, so load can go above it.
- `available_now_mva`: extra load at peak time before it counts as constrained. Zero or less means no room.
- `available_in_5_years_mva` and `available_in_10_years_low_mva` / `_high_mva` are forecasts that allow for expected growth
  and committed upgrades.
- `constraint_now` and `constraint_forecast`: `Security` means load is above what can be kept on when something fails.
  `Capacity` means load is above everything the substation can carry. `No constraint` is the company's own entry.
- `constraint_forecast_year` is as the company wrote it: mostly the number of years ahead, `10+` for later, `None` for none.
  The source does not explain the numbers, so do not turn them into a date.
- Some companies mark a constraint and still give spare capacity. `meta.warnings` names them: quote both.
- `solution`, `solution_progress` and `explanation` are the company's own words.
- `null` is a figure the company did not give, not zero.
- Plain text shows the main columns; `--json` has them all.

`latest_data` is the end of the year the figures describe, 31 March. They are planning forecasts made around then, not live
readings.

## Limits

- **Not a connection offer.** Spare room at a substation does not mean a line or transformer in the street has any. Only the lines company can say.
- Companies work out the figures in their own way. Some enter zero where others give a negative figure; compare companies with care.
- Only 2025 and later: the form asked for other measures before.
- Power cuts and company results: `nz-lines-companies`. Transpower's national grid is not covered.
- [CC BY 4.0](https://www.comcom.govt.nz/using-our-website/copyright/) excludes identified third-party material. Credit the Commerce Commission and the lines company.

Exit codes: 2 unknown name, company or year, 4 blocked, 5 source down, 6 source changed.
See [references/source-notes.md](references/source-notes.md). Check with
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).

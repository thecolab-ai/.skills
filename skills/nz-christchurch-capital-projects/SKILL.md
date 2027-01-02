---
name: nz-christchurch-capital-projects
description: "Find Christchurch City Council capital projects, New Zealand, by name, suburb word or place: what phase a council building project, cycleway, pipe renewal, park, library or red zone project is at, its budget band and estimated start and finish. Use for \"when will the cycleway near me be finished\", \"what is the council building here\" or \"how much will it cost\". Bands and estimates only, no exact cost or spending. Not NZTA, Government or private building work."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "government"
  thecolab.source_owner: "Christchurch City Council"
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
  thecolab.source_url: "https://gis.ccc.govt.nz/server/rest/services/OpenData/Regulatory/FeatureServer/10"
  thecolab.allowed_domains: "gis.ccc.govt.nz,www.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch capital projects

Christchurch City Council's register of building, renewal and upgrade projects,
from early ideas to closed work. Run from the repository root.

```bash
python3 skills/nz-christchurch-capital-projects/scripts/cli.py --search "cycleway heathcote" --json
python3 skills/nz-christchurch-capital-projects/scripts/cli.py --address "53 Hereford Street" --radius 1500 --hide-closed --json
python3 skills/nz-christchurch-capital-projects/scripts/cli.py --search "akaroa" --activity "Water Supply" --json
python3 skills/nz-christchurch-capital-projects/scripts/cli.py --phase "Construction" --limit 50 --page 2 --json
python3 skills/nz-christchurch-capital-projects/scripts/cli.py --project 63666 --json
python3 skills/nz-christchurch-capital-projects/scripts/cli.py --bbox 172.66,-43.53,172.72,-43.50 --hide-closed --format geojson
```

- `--search` needs every word somewhere in the title or description. Macrons and
  case do not matter. Try a street, suburb or facility name, then fewer words.
- `--activity` finds every council activity that contains the words, because the
  source spells some two ways. `activities_matched` lists them.
- `--phase` takes the published phase or part of it. `Close` and `Closed` are
  separate phases. `--hide-closed` leaves both out.
- Place: `--address` (a Christchurch street address), `--lat` with `--lon`, or
  `--bbox west,south,east,north`. `--radius` is up to 10000 metres, default 1000.

## Reading the answer

- **`budget_band` is one of four bands**, such as `$2m to $20m`. There is no exact
  cost, spending or tender price. Never turn a band into a figure.
- **Dates are the council's estimates and are often null.** Null means not
  published. `estimate_passed` marks an estimated finish that has gone by on a
  project not listed as closed. It does not say why.
- Quote `phase` as published. `Concept`, `Candidate`, `Plan` and `Initiate` are
  early stages, so the work may not go ahead. `N/A` means that no phase is given.
- **The source has no edit date.** Give the retrieval time and say that the age of
  the entry is unknown. For a decision, send people to the council.
- **Each project is one approximate point.** "Within 1 km" is about that point, not
  the edge of the works. Citywide programmes can be pinned to an address in the
  central city, so check the title before calling a project local. A long cycleway near a house can be missed, so also use
  `--search` with the street or suburb.
- `by_phase` counts every match, not only the page shown.
- Titles use council short forms: WS water supply, WW wastewater, SW stormwater.

For resurfacing of one street use `nz-christchurch-road-renewals`.

Data: [Christchurch City Council, Capital Programme Project (OpenData)](https://www.arcgis.com/home/item.html?id=d91b1185d8274e17b081686540e7185e),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the council.
See [references/source-notes.md](references/source-notes.md) for fields and limits.

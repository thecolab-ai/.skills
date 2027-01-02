---
name: nz-climate-projections
description: "How will the climate change at a New Zealand farm, town or address? Projected change in frost days, hot days, rainfall, heavy rain, dry days, drought (evapotranspiration deficit) and growing degree days at one point, for 2021-2040, 2041-2060 and 2080-2099 under low, middle and high emissions, from the Ministry for the Environment's 5 km grid. Needs latitude and longitude. Not weather forecasts, past weather, sea level, flood maps, or crop and property advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Ministry for the Environment"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "30d"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://arcgis.mfe.govt.nz/image/rest/services/Unrestricted/MfE_CMIP6_NZ_Climate_Projections/ImageServer"
  thecolab.allowed_domains: "arcgis.mfe.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ climate projections

Run `scripts/cli.py`. Add `--json` for full records with sources.

```bash
python3 scripts/cli.py point --lat -43.8 --lon 171.8 --topic frost
python3 scripts/cli.py point --lat -38.4 --lon 177.8 --topic rain --season winter
python3 scripts/cli.py point --lat -37.8 --lon 175.4 --topic drought --period 2080-2099
python3 scripts/cli.py point --lat -45.2 --lon 169.6 --topic growing --scenario middle
```

- Topics: `frost`, `heat`, `rain`, `drought`, `growing` (growing degree days), or `all`. `all` makes five requests and is slow.
- Periods: 2021-2040, 2041-2060 (default), 2080-2099, or `all`.
- Scenarios: `low` (SSP1-2.6), `middle` (SSP2-4.5), `high` (SSP3-7.0). All three by default.
- Coordinates only. Find them with a place or address skill first.

## Reading the answer

- Each result gives a modelled baseline value and the **change** from it. "-13.4 days" means 13.4 fewer frost days a year, not 13.4 days.
- With `--season`, counts and totals cover that season only. Do not give them as yearly figures.
- Always name the baseline. The source has two, 1995-2014 (default) and 1986-2005. Pick one and never mix them.
- Rainfall changes are percentages. Drought is potential evapotranspiration deficit in millimetres: higher means drier.
- Give the range across scenarios rather than one number, unless the user asked for one path.
- These are averages over 20 years from climate models. They do not say what will happen in any one year.
- One value covers about 5 km by 5 km. It cannot describe a paddock, a frost hollow or a hill face.
- Do not say a crop will or will not grow, or give property or insurance advice. Return the figures.

Coverage: one rural point in each of 15 regions and one on Stewart Island returned data on 22 December 2026. The Chatham Islands are not covered. Sea and some coastal cells return an error, not a zero.

Terms: CC BY 4.0 by the Ministry for the Environment, crediting NIWA, with an acceptable use policy. See [source notes](references/source-notes.md). Tests: `scripts/test_contract.py` and `scripts/smoke_test.py`.

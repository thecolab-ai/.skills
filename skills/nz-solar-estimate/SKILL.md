---
name: nz-solar-estimate
description: "Estimate how much electricity solar panels would make at a New Zealand location (latitude and longitude), by year and month, for a given size, roof slope and direction, using the European Commission's free PVGIS model. Use for 'how much power would 5 kW of panels make in Nelson', 'is a west-facing roof much worse', 'how little will I get in June'. Returns the model's figures and assumptions only: no shading from trees, savings, payback or advice. For how many homes have solar use nz-electricity."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "European Commission Joint Research Centre"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://re.jrc.ec.europa.eu/pvg_tools/en/"
  thecolab.allowed_domains: "re.jrc.ec.europa.eu,joint-research-centre.ec.europa.eu"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ solar estimate

What the European Commission's PVGIS model says a solar system would produce at a
New Zealand location. No key. Standard library only.

```bash
python3 skills/nz-solar-estimate/scripts/cli.py estimate --lat=-41.27 --lon=173.28 --kw 5 --tilt 25 --facing north
python3 skills/nz-solar-estimate/scripts/cli.py compare-facing --lat=-36.85 --lon=174.76 --kw 5 --tilt 25 --json
python3 skills/nz-solar-estimate/scripts/cli.py monthly --lat=-45.87 --lon=170.5 --kw 5 --tilt 40 --bearing 340
```

Write a negative latitude as `--lat=-41.27`. `--facing` takes `north`,
`north-east`, `east` and so on; `--bearing` takes compass degrees (0 north, 90
east). Size, slope and direction are required: ask the user, or say which values
you assumed.

## Reading the answer

- Report only what the model returned, with its inputs and `meta.assumptions`:
  weather years, 14% system loss unless `--loss` changes it, and mounting type.
- `kwh_a_year` is a long-run average. `year_to_year_variation_kwh` is the standard
  deviation between years.
- Hills on the horizon are included. **Trees, chimneys and neighbouring buildings
  are not**, and they can matter more than direction.
- `--mounting free` assumes air can move behind the panels. `--mounting building`
  is for panels built into the roof and gives about 4% less. PVGIS says a normal
  roof mount falls between the two.
- Do not turn this into savings, payback or a recommendation. The skill does not,
  and it leaves out how much power the home would use itself.

## Limits

- New Zealand and the Chatham Islands only. The model is run in Europe on global
  weather data with a grid about 30 km wide, so it misses local cloud and fog.
- PVGIS's "optimal angle" option is not offered: it returned a flat panel for
  Dunedin, worse than a north-facing slope.
- robots.txt disallows automated access to this host, although PVGIS publishes the
  API for programs to use (30 calls a second per address); check that your use is
  allowed. `estimate` and `monthly` make one request, `compare-facing` five.
- Terms: free, with no restriction on use. Show "Data and calculations based on
  PVGIS – © European Union, Joint Research Centre" with the results
  (<https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/general-information/usage-conditions-data-protection_en>).

Exit codes: 2 bad input or a point over the sea, 4 blocked, 5 source down (PVGIS
sends requests to a notice page while it is out of service), 6 source changed. See [references/source-notes.md](references/source-notes.md). Check with
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).

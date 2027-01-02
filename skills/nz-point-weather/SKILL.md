---
name: nz-point-weather
description: "Weather for any farm, paddock or other point in New Zealand by latitude and longitude, no key: the hourly forecast (temperature, rain, wind, humidity) and daily history since 1981 (rain, temperature, humidity, wind, solar), with optional growing degree days and evapotranspiration. Use for rain so far this season, wind over the next two days, or season-to-date growing conditions. History is a modelled grid of about 50 km, not a gauge. Does not give spray, shearing, lambing or frost advice, weather warnings, or station records (use nz-climate-history)."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "MET Norway; NASA POWER"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "30m forecast, 6h history"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://api.met.no/weatherapi/locationforecast/2.0/documentation"
  thecolab.allowed_domains: "api.met.no,power.larc.nasa.gov"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ point weather

Return source data for one point. Leave decisions about spraying, shearing,
lambing, irrigation and frost protection to the user.

```bash
python3 skills/nz-point-weather/scripts/cli.py forecast --lat -40.9787 --lon 175.6364 --hours 48
python3 skills/nz-point-weather/scripts/cli.py forecast --lat -46.32 --lon 168.27 --hours 240 --json
python3 skills/nz-point-weather/scripts/cli.py history --lat -40.9787 --lon 175.6364 --from 2026-09-01 --summary
python3 skills/nz-point-weather/scripts/cli.py history --lat -38.66 --lon 177.98 --from 2026-09-01 --to 2026-12-15 --gdd-base 10 --et0 --json
```

- `forecast` is MET Norway's model: hourly for about 2.5 days, then every 6 hours
  to about 9 days. Each step has temperature, dew point, humidity, wind at 10 m,
  cloud, pressure and rain. `precipitation_period_hours` says whether the rain is
  for the next 1 or 6 hours. There are no gusts or rain probabilities.
- `history` is NASA POWER's daily model. `--to` defaults to today, and recent days
  come back as missing. It starts on 1981-01-01, but solar (so evapotranspiration
  too) only on 1984-01-01; both start a day later in the Chathams. `--summary`
  leaves out the daily rows.
- `--gdd-base C` and `--et0` add growing degree days and reference
  evapotranspiration. NASA does not supply these: they are calculated here with
  published formulas, and every such field name ends in `_calculated`.

## Say this with the answer

- **History is modelled on a grid of about 50 km.** In tests against nine rain
  gauges, its season rain totals ran from 24% low to 60% high. Prefer a nearby
  council gauge or a station record where there is one.
- **Quote the day count with any total.** Missing days are null and are left out
  of totals; they are not zero. Rain usually lags about 4 days, and solar (so
  evapotranspiration too) about 5.
- **Never give a frost all-clear.** At one Wairarapa station the history showed 1
  of 28 days at or below 0 °C, and a forecast above 0 °C does not rule out ground
  frost.
- Times: forecast steps carry UTC and local time. History days follow local solar
  time, close to NZ standard time.
- Units are in the field names: `_c`, `_mm`, `_ms` (metres per second), `_mj_m2`.

Coverage is the mainland, Stewart Island and the Chathams. Other points are an
input error. A forecast more than 24 hours old, a changed unit or a missing column
is an error, not a partial answer.

## Terms

- MET Norway: [NLOD 2.0 and CC BY 4.0](https://api.met.no/doc/License); commercial
  use is allowed, and you must credit MET Norway.
- NASA POWER: NASA's general licence says "There are no restrictions on the usage
  of these data"; no POWER-specific licence was found.
  [POWER asks to be cited](https://power.larc.nasa.gov/docs/referencing/).
- POWER's `robots.txt` disallows `/api/`, while NASA documents that API for programs
  to call. The CLI makes one request per lookup. Do not loop it over many points.

The CLI sends an identifying User-Agent with this repository's address, which MET
Norway requires, and caches answers (30 minutes for forecasts, 6 hours for history).
See [references/source-notes.md](references/source-notes.md) for fields, formulas
and the gauge test. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for live checks.

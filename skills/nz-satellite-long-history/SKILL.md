---
name: nz-satellite-long-history
description: "Give up to 26 years of coarse satellite greenness (NDVI, EVI) or land surface temperature at a New Zealand point, from NASA MODIS, 2000 to now. Gives the latest reading, a history between dates, and the same weeks in every year with the range of earlier years. Use for is this unusual for the time of year, long-term greenness, was 2008 or 2013 browner, surface temperature history. Not for single paddocks, air temperature, pasture cover or growth."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "NASA"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-REST-JSON"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://modis.ornl.gov/rst/api/v1/"
  thecolab.allowed_domains: "modis.ornl.gov,earthdata.nasa.gov"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Satellite Long History

Reads one MODIS pixel at a point from NASA's ORNL DAAC. No key. Works for
mainland New Zealand and the Chathams.

| `--measure` | Terra | Aqua | Each value |
|---|---|---|---|
| `greenness` (default) | MOD13Q1, from 18 Feb 2000 | MYD13Q1, from 4 Jul 2002 | best view in 16 days |
| `temperature` | MOD11A2, from 18 Feb 2000 | MYD11A2, from 4 Jul 2002 | average of clear passes in 8 days, day and night |

**Terra has ended.** NASA stopped its science data on 1 December 2026. Aqua was
still collecting in December 2026, so new readings come from Aqua only.

## Commands

Run from the repository root.

```bash
python3 skills/nz-satellite-long-history/scripts/cli.py latest --lon 171.7612 --lat -43.9043 --json
python3 skills/nz-satellite-long-history/scripts/cli.py latest --lon 171.7612 --lat -43.9043 --measure temperature
python3 skills/nz-satellite-long-history/scripts/cli.py history --lon 175.6021 --lat -40.3042 --from 2012-10-01 --to 2013-04-30 --json
python3 skills/nz-satellite-long-history/scripts/cli.py same-weeks --lon 171.7612 --lat -43.9043 --satellite aqua --json
```

`same-weeks` uses a 32-day window ending with the newest period in the archive.
Change it with `--to`, `--days` and `--from-year`.

**The source is slow**: one to four seconds for each period. `latest` takes up to
a minute, `same-weeks` one to four minutes for both satellites, and one
satellite's full greenness history about ten. `--satellite` halves the wait.
`scripts/run_skill.py` stops after 60 seconds, so run long requests through
`scripts/cli.py` directly.

## Reading the answer

- **Never mix Terra and Aqua.** They pass at different times of day. Compare Aqua
  with earlier Aqua, and Terra with earlier Terra.
- **Size.** A greenness pixel is nominally 250 m, about 6 ha. A temperature pixel
  is nominally 1 km, about 100 ha. A reading usually covers more than one paddock.
  For a single paddock since 2017 use `nz-satellite-greenness`.
- **Check `edge_note`.** Pixel rows fall on round latitudes such as -43.9, where
  two pixels fit the point equally well. At one such point they differed by
  4.4 C. Use a point well inside the area, and see `pixel` for the one read.
- Greenness has a real date, `nz_date`, inside its 16 days. `date_unknown` in
  `flags` means the source's day did not fit the period.
- Temperature lists the clear days averaged, in `clear_nz_dates`. Few days is
  weak evidence.
- `quality` is `good`, or `marginal` / `other` where NASA says to look closer.
- In `same-weeks`, a year's figure is the median of its readings in the window.
  `earlier_years` has the lowest, median and highest of those, and the years with
  none. Say how many years there were.
- `partial: true` means something could not be read. Pass on `meta.warnings`.
  A period under `could_not_read` is not cloud and not empty.

Rejected periods are listed under `refused` with a reason: `cloud`,
`snow_or_ice`, `water`, `quality_too_low`, `out_of_range`, `no_data` (sea, or no
usable view) or `not_held`. `not_in_archive` lists satellite outages.

## Limits

- **Land surface temperature is not air temperature.** It is the skin of the
  ground, roofs and leaves, on clear days only. Over a lake it is the water.
- **Do not read a temperature trend across the drift.** Terra has passed earlier
  each year since 2020 and Aqua later since 2021. NASA says this affects how the
  daily cycle is sampled. `same-weeks` ranges `average_pass_solar_hour` beside the
  temperature: if this year's is outside the earlier range, say so and do not call
  the year hot or cold. In November to December 2026 both satellites' daytime passes were.
- Never convert greenness to kilograms of feed, cover or growth.
- The newest period can be listed before the service can read it.
- NASA's similar VIIRS products stop in 2024 on this service, so they are left out.
- The point's coordinates are sent to the service.

## Terms

NASA Earth science data is free and open, with a request to cite: see
`meta.citation`, `series[].doi` and the
[data use policy](https://earthdata.nasa.gov/earth-observation-data/data-use-policy).

See [references/source-notes.md](references/source-notes.md) for the quality
rules, checks and NASA's drift statements. Verify with
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (offline plus
one live check).

---
name: gwrc-hilltop-nz
description: "River levels and flows, rainfall, soil moisture and groundwater from council gauges in Northland, Gisborne, Hawke's Bay, Taranaki, Manawatū-Whanganui (Horizons), Wellington and Wairarapa, Nelson, Tasman, Marlborough, West Coast and Southland. Use for how high or low a river is now, how much rain fell at a gauge, rain since a date, how dry the soil is, and whether that is low or high for the time of year against the same dates in past years. Measured readings with their age. Not for Auckland, Bay of Plenty or Otago (akl-rainfall), Waikato or Canterbury, forecasts, flood warnings or irrigation bans."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland,gisborne,hawkes-bay,taranaki,manawatu-whanganui,wellington,nelson,tasman,marlborough,west-coast,southland"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "New Zealand regional and unitary councils"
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
  thecolab.source_url: "https://hilltop.gw.govt.nz/data.hts"
  thecolab.allowed_domains: "hilltop.gw.govt.nz,data.hbrc.govt.nz,hydro.marlborough.govt.nz,hilltop.nrc.govt.nz,envdata.tasman.govt.nz,hilltopserver.horizons.govt.nz,hilltop.gdc.govt.nz,odp.es.govt.nz,hilltop.wcrc.govt.nz,extranet.trc.govt.nz,envdata.nelson.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Council river, rain, soil moisture and groundwater gauges

## Goal

Return what council gauges measured, with units, time zone and age, for eleven
regions. The name is historical: Wellington (`gwrc`) is only the default council.

| `--council` | Area | Rain | Rivers | Soil | Groundwater |
|---|---|---|---|---|---|
| `northland` | Northland | yes | yes | yes | yes |
| `gisborne` | Gisborne, East Coast | yes | yes | yes | yes |
| `hbrc` | Hawke's Bay | yes | flow only | yes | hand-read |
| `taranaki` | Taranaki | yes | yes | yes | no |
| `horizons` | Manawatū, Whanganui, Tararua, Ruapehu | yes | yes | yes | yes |
| `gwrc` | Wellington, Wairarapa (default) | yes | yes | yes | yes |
| `nelson` | Nelson city | months old | mostly old | no | no |
| `tasman` | Tasman, Golden Bay | yes | yes | no | no |
| `marlborough` | Marlborough | yes | yes | yes | yes |
| `westcoast` | Buller, Grey, Westland | yes | yes | no | no |
| `southland` | Southland, Fiordland | yes | yes | yes | yes |

## Do not use this for

- Auckland, Bay of Plenty or Otago (use `akl-rainfall`). Waikato and Canterbury
  are not covered: Waikato's terms may need written consent, and Canterbury's
  river data needs an account.
- Flood or weather warnings. Readings are raw and can be hours old.
- Whether a farm may irrigate. A flow reading is not a restriction status.
- River water quality (use `lawa-nz`), tides (`nz-tides-surf`) or forecasts.

## Commands

```bash
python3 skills/gwrc-hilltop-nz/scripts/cli.py councils
python3 skills/gwrc-hilltop-nz/scripts/cli.py rivers --council gisborne --search waipaoa --json
python3 skills/gwrc-hilltop-nz/scripts/cli.py rainfall --council taranaki --hours 24 --limit 20 --json
python3 skills/gwrc-hilltop-nz/scripts/cli.py soil --council southland --json
python3 skills/gwrc-hilltop-nz/scripts/cli.py groundwater --council marlborough --limit 10
python3 skills/gwrc-hilltop-nz/scripts/cli.py season --site "Tauherenikau at Racecourse" --from 2026-09-01 --json
python3 skills/gwrc-hilltop-nz/scripts/cli.py compare --council marlborough --site "Awatere River at Awapiri" --measurement Flow --years 10
python3 skills/gwrc-hilltop-nz/scripts/cli.py compare --council gisborne --site "Gisborne Airport Met Station" --measurement "Soil Moisture" --json
python3 skills/gwrc-hilltop-nz/scripts/cli.py sites --council hbrc --search tukituki --limit 10
python3 skills/gwrc-hilltop-nz/scripts/cli.py measurements --site "Hutt River at Taita Gorge"
python3 skills/gwrc-hilltop-nz/scripts/cli.py latest --site "Hutt River at Taita Gorge" --measurement Flow --json
python3 skills/gwrc-hilltop-nz/scripts/cli.py collections --council horizons
```

All take `--json`, and all but `councils` take `--council KEY`.

- `rivers [--hours N] [--search TEXT] [--limit N]`: latest hourly average level and
  flow per site, window range, and rising/falling/steady.
- `rainfall [--hours N] [--search TEXT] [--limit N]`: total per gauge over the window
  ending at its last report, wettest first (window up to 168 hours).
- `soil` / `groundwater [--search TEXT] [--max-age-hours N] [--limit N]`: latest
  reading per sensor or bore. Default age limits are 48 hours and 45 days.
- `season --site NAME --from DATE [--to DATE] [--years N] [--measurement NAME]`: rain
  total since a date (up to 366 days), and the same dates in earlier years.
- `compare --site NAME --measurement NAME [--week-ending DATE] [--years N]`: one
  week's average (total for rain) against the same week in earlier years.
- `latest --site NAME --measurement NAME [--exact-request-as] [--window-hours N]`: one
  site's newest value. A plain label picks the freshest matching series; add
  `--exact-request-as` to use a literal `request as` value instead.
- `sites [--measurement NAME] [--search TEXT] [--limit N]`: names and coordinates.
- `measurements --site NAME`: series at a site, with units, dates and `request as` names.
- `collections` and `councils`: what each server offers. `rivers` and `rainfall` also
  take `--collection NAME` to read a different collection.

## Reading the answer

- **Time zone.** Ten of the eleven servers print NZ standard time all year, checked on
  each one. Times come back with `+12:00`, so in summer they read an hour behind a
  clock on the wall. Days in `season` and `compare` run midnight to midnight on that clock.
- **West Coast times are uncertain in summer.** Its gauges disagree, some on standard
  and some on daylight time. When a time could be either, it has no offset,
  `time_certain` is false, and `age_hours` is the older possibility.
- **Age.** Every reading has `age_hours`. Region lists leave out old gauges and count
  them, and `gauges_without_a_reading` or `sites_without_a_reading` counts those that sent nothing. `newer_total_unreadable` on a rain gauge means its latest total could not be read, so an older one is shown; `newer_value_unreadable` says the same for the other commands. If every gauge is old, the command fails and says how old the newest is.
- **Modelled and future values.** Horizons mixes forecasts in with readings. Region
  lists drop and count them; `latest` marks one with `modelled: true`.
- **Units differ by council.** `latest_value` and `units` are as published.
  `standard_value` and `standard_units` give m3/s, m or %.
- **Partial totals.** `complete` is false if any day in the period has no record, so a rain
  total is too low.
- **Other years.** `years_used` says how many years the comparison rests on, and
  `years_excluded` gives the reason for each one left out. No comparison is given with
  under 3 usable years, or when over 5% of days are missing. It is the gauge's own
  past, not the official 1991-2020 normal. Marlborough serves only ten years.
- **Soil moisture** measures differ (Southland reports percent of pores filled). Compare
  a sensor with its own past, not with another sensor.
- **Groundwater** levels use different zero points, so do not compare bores.
- **Private data is left out.** Water meters, consent records and bores labelled with a
  landowner's name are refused or cut down to the bore number (`Bore GPF106`, `GW 105`),
  which `--site` accepts. A shortened name in `source_url` will not reload the page.
  `withheld_sites` counts what was dropped.

## Reuse terms

Each answer carries the council's `licence`. Only Wellington and Hawke's Bay state
CC BY 4.0. **Commercial use is barred or needs permission** for Northland, Tasman,
Marlborough, Gisborne, Southland, Taranaki and Nelson, and Nelson also needs written
consent to reproduce anything. Horizons allows business use but not republishing
substantial amounts. No terms were found for West Coast data. Quotes and links are in
`references/source-notes.md`.

## Limits

- Northland, Tasman, Horizons and Nelson servers time out from some hosts outside New
  Zealand. That is an "upstream unavailable" error, not missing data.
- Tasman's server has a robots.txt that disallows all automated fetching. Its older
  commands still work for one-off questions; `soil`, `groundwater`, `season` and
  `compare` are not offered there. Do not poll it.
- Gisborne and Southland offer plain HTTP only.
- `season` and `compare` send one request per year, one after another.

## Resources

- CLI: `scripts/cli.py`; council registry: `scripts/councils.py`
- Contract test: `scripts/test_contract.py`; smoke test: `scripts/smoke_test.py`
- Endpoints, collections, clock evidence and terms: `references/source-notes.md`

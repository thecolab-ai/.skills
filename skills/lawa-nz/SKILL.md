---
name: lawa-nz
description: "Look up New Zealand environmental monitoring from Land, Air, Water Aotearoa (LAWA): air quality and winter smoke (PM10, PM2.5) by town, lake health and whether a lake is improving, groundwater nitrate and E. coli, estuary mud and metals, how often a beach, river or lake failed its swimming-water tests, river water quality, and current swim-site advice. Use for questions such as how bad is the air in Timaru, is Lake Rotorua improving, or how often has this beach failed. Shows the date of every sample. Regional monitoring sites only; not a drinking-water test or a safety decision."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Land Air Water Aotearoa"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api-and-downloads"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "until LAWA publishes a new file"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.lawa.org.nz"
  thecolab.allowed_domains: "www.lawa.org.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# LAWA NZ

## Goal

Query public LAWA environmental monitoring site and indicator data with a deterministic read-only CLI.

## CLI

```bash
python3 skills/lawa-nz/scripts/cli.py air --site timaru --json
python3 skills/lawa-nz/scripts/cli.py lakes --site "lake rotorua" --json
python3 skills/lawa-nz/scripts/cli.py groundwater --region Canterbury --indicator nitrate --limit 5 --json
python3 skills/lawa-nz/scripts/cli.py estuaries --site tamaki --samples 5 --json
python3 skills/lawa-nz/scripts/cli.py swim-history --site hikuwai --samples 5 --result red --json
python3 skills/lawa-nz/scripts/cli.py swim-sites --query beach --limit 10
python3 skills/lawa-nz/scripts/cli.py river-sites --query waikato --json
python3 skills/lawa-nz/scripts/cli.py indicators --lawa-id ARC-00001 --json
```

From LAWA's published data files (updated about once a year):

- `air` - daily PM10 and PM2.5 since 2016 at about 70 sites: average and highest day for each year, 10-year trend
- `lakes` - samples since 2004 at about 220 sites, graded state, trends over 5 to 20 years, Trophic Level Index by year
- `groundwater` - nitrate, E. coli, chloride, phosphorus and conductivity since 2004 at about 1,080 bores, with medians and trends
- `estuaries` - mud, metals and seabed-life results since 2010
- `swim-history` - swimming-water tests from the 2020/21 season on, counted by season as suitable, caution or unsuitable

All five need `--site WORDS` or `--region NAME`, and accept `--indicator`, `--from`/`--to` dates, `--samples N` (newest N tests), `--limit N` sites and `--json`. `swim-history` also takes `--result green|amber|red` and `--include-non-routine`.

From LAWA's website:

- `swim-sites [--query TEXT] [--limit N] [--json]` - current swimming advice cards
- `river-sites [--query TEXT] [--limit N] [--json]` - river-quality map sites and regions
- `indicators [--lawa-id ID] [--parameter PARAM] [--limit N] [--json]` - river indicator summaries

## Reading the results

- Always give the date. Each reading has `sampled`, each site has `first_sample` and `last_sample`, and `meta.latest_data` is the newest sample in the whole file. Some sites stopped years earlier.
- `value` keeps `<` and `>`. `<0.002` means below what the laboratory could measure, not zero. `number` is the figure alone and `limit` says `below` or `above`.
- A sample LAWA lists without a number, such as `*` or `NA`, shows `no figure`, and `samples_without_a_figure` counts them. They are not zero, and yearly air averages leave them out.
- `swim-history` is a record of past tests, never advice for today. Seasons run July to June. Only routine tests are counted by season; `non_routine_left_out` says how many follow-up tests were not. `latest` and `samples` include them, marked by `sample_type`. `--result` only chooses which tests `--samples` lists.
- LAWA's air file has a few days with two different readings. They are left out of the yearly averages, highest days and day counts, counted in `days_with_conflicting_readings`, and listed with both figures in `conflicting_readings` and a warning.
- `latest` can hold several results for one indicator when LAWA lists more than one for that day, at the same time or at different times. Report all of them, including two that read the same: LAWA lists both and the counts include both. Swimming `tests` count results, not days.
- Lake sample times are as LAWA lists them, and are never converted. `time_zone` is LAWA's label. Do not convert from it: most samples LAWA marks `UTC` (Bay of Plenty, Otago) are timed 8 am to 3 pm, which looks like New Zealand time, and most `UTC - derived` times are just midnight. `order_uncertain_for` and a warning say when two labels leave the order of samples in doubt.
- `state`, `trends` and `trophic_level_index` are LAWA's own figures for its own periods. `--from` and `--to` do not change them. Lake state has its year in `to_year`; the groundwater file gives none. Groundwater ammoniacal nitrogen has a state figure but no individual samples.
- An air site can have a trend result but no samples in LAWA's file (`LAWA-104163` is one). It is listed with its trend, no position and a warning.
- LAWA files a few site ids under two estuaries or towns. Each name is a separate result with only its own samples, and `also_listed_as` gives the other name.
- **Auckland Council swimming data are not in LAWA's file.** Some Canterbury estuary results are missing too. The command says so rather than returning nothing.
- Air averages and yearly highs are worked out here from the daily figures. LAWA chose many sites because air was expected to be poor, so do not call one site the average for a town.
- Groundwater results leave out council site names, because some name the landowner or a street address, and round positions to about 1 km.
- Unknown sites, regions and indicators are errors. A site with no samples in the date range is listed with a warning.

## Access, cache and terms

- LAWA refuses many networks outside New Zealand (exit 4). Run it from New Zealand.
- The first use of each data command downloads a 1.5 to 20 MB Excel file and builds a local copy of up to 60 MB in the user's cache folder (`thecolab-lawa-nz`), which takes 5 to 60 seconds. Later runs only check for a newer file. Copies of replaced files are kept; deleting the folder is always safe.
- robots.txt disallows automated access to `/umbraco/`, the path that `swim-sites`, `river-sites` and `indicators` use; check that your use is allowed. It allows the download page and data files.
- Data licence: [CC BY 4.0 except where stated](https://www.lawa.org.nz/download-data). Credit LAWA and the council in `agency`. Some rows state no licence: see `row_licences`.

## Resources

- CLI: `scripts/cli.py`; data-file reader: `scripts/workbooks.py`
- Smoke test: `scripts/smoke_test.py`
- API notes: `references/api-notes.md`; source notes: `references/source-notes.md`

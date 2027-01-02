---
name: nz-daily-air-passengers
description: "Daily counts of international air passengers arriving in and departing from New Zealand, published by Customs for every day since 1 January 2020, with the printed monthly totals. Use for how many people flew into or out of New Zealand on a date, over Christmas, during the Covid border closure or in a month, and for the raw daily border passenger (PAX) numbers. Whole country only: not by airport, airline, country or nationality, not live flight arrivals, domestic travel, cruise passengers or migration estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "New Zealand Customs Service"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.customs.govt.nz/information-releases-and-legislation/statistics/passenger-statistics"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ daily air passengers

Air passengers arriving in and departing from New Zealand, for each day since 1 January 2020.
Customs publishes one report a year and extends the current one about once a month.

```bash
python3 skills/nz-daily-air-passengers/scripts/cli.py days 2026-11-30
python3 skills/nz-daily-air-passengers/scripts/cli.py days 2025-12-20 2026-01-05 --json
python3 skills/nz-daily-air-passengers/scripts/cli.py months 2025
```

- `days` takes one date or a first and last date (YYYY-MM-DD). `--limit` is 400 days by default.
- `months` takes a year and gives the totals Customs prints for each month.
- A few seconds a year of data is normal: the reports are PDFs.

## Reading the answer

- Numbers are passenger movements, not different people. Someone who leaves and returns counts
  in both columns.
- They cover commercial air passengers for the whole country. They do not split by airport,
  airline, nationality or purpose, and do not say whether crew or transit passengers are in.
- `meta.latest_data` is the last day in the newest report read. Yesterday's number is never
  there. A date that is not out yet is an error, or a partial answer when only some days are
  out. Do not estimate it.
- `released_printed` is the release date on the report. Customs may amend numbers later.
- `matches_daily_rows` says whether a printed monthly total equals the sum of its days. A note
  gives the difference if not.
- No yearly total is printed. If you add months up, say it is your sum.
- Very low numbers in 2020 and 2021 are real: the border was closed. Zero can be a true count.

These are not migration or tourism statistics. Stats NZ publishes those. For live flights use
`nz-airports`.

See `references/source-notes.md` for the report layout.

## Terms

Customs publishes this under the [Creative Commons Attribution 4.0 licence](https://creativecommons.org/licenses/by/4.0/):
[copyright](https://www.customs.govt.nz/about-us/about-this-website/copyright) and
[terms of use](https://www.customs.govt.nz/about-us/about-this-website/terms-of-use).
Keep this attribution: "This work is based on/includes New Zealand Customs data which is
licensed by New Zealand Customs Service for re-use under the Creative Commons Attribution
4.0 International licence." Logos and third-party material are not covered. Customs says
the site is general information, not legal advice, and may change without notice.

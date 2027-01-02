---
name: nz-otago-live-rivers-rainfall
description: "Get the latest Otago river levels, river flows, lake levels and rainfall totals from Otago Regional Council, such as the Taieri, Pomahaka, Manuherikia, Shotover, Kakanui, Cardrona or Water of Leith, by site or catchment. Gives water level, flow, above or below median, and rain over the last 1, 2, 6, 24 and 48 hours and 7 days, each with its reading time. Provisional readings, not flood warnings, forecasts, river history or safety advice. Partner-owned stations such as Lake Wānaka are named but not returned."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "Otago Regional Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.orc.govt.nz/environment/water-care/water-data"
  thecolab.allowed_domains: "www.orc.govt.nz,envdata.orc.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Otago river levels, flows and rainfall now

The two summary tables behind [Otago Regional Council's water data page](https://www.orc.govt.nz/environment/water-care/water-data).
They change through the day and are provisional.

## Commands

Run from this directory. Both commands accept `--json`.

```bash
python3 scripts/cli.py levels --site Pomahaka
python3 scripts/cli.py levels --catchment Taieri --json
python3 scripts/cli.py rain --catchment "South Otago" --json
```

- `levels` gives water level, flow and the council's status, such as `Above Median` or `High Flow`.
- `rain` gives totals for the last 1, 2 and 6 hours and 1, 2 and 7 days, up to each reading time.
- To answer "how much rain fell nearby", take the `catchment` from `levels` and ask `rain` for it.
- Names match in part and ignore macrons. The source spells the river `Manuherikia` and its catchment
  `Manuherekia`. An unknown name is an error.

## Answering

- Always give the reading time. Times are New Zealand Standard Time (UTC+12) all year, so add an hour
  for daylight time. Point out any site listed in `notes` as old.
- A water level is measured from the site's own zero point. `102.37 m` at Waipahi is not a depth. Do not
  compare levels between sites.
- `null` means the council shows no value. It does not mean zero.
- Stations owned by partners, such as Lake Wānaka, Lake Wakatipu at Willow Place and Clutha at Clyde, are named in
  `partner_sites_not_returned` with a link. Say that the reading exists there. Do not say there is none.
- If `partial` is true, name the skipped sites.
- Do not call this a flood warning or say if a river is safe. For warnings send people to the council's
  flood pages and Civil Defence. For checked past records use `akl-rainfall`, which covers Otago history.

## Terms

© Otago Regional Council. The [terms](https://www.orc.govt.nz/privacy-and-tscs) allow personal, informational
and not-for-profit use, with a prominent acknowledgement of the council's copyright. The
[portal disclaimer](https://envdata.orc.govt.nz/AQWebPortal/Disclaimer) says data may be provisional and unchecked.

See [source notes](references/source-notes.md) for the table layout.

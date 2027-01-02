---
name: nz-petroleum-wells
description: "Look up New Zealand oil and gas wells and petroleum exploration reports: which wells were drilled in a field such as Mangahewa, Turangi, Maui or Kapuni, when drilling started and ended, how deep they go, whether they are producing, suspended or plugged, and whether they found oil, gas or nothing. Search by well, field, permit, status, date or near a place, and find open technical reports by basin. From New Zealand Petroleum & Minerals' Geodata Catalogue. Use for \"latest wells drilled in Taranaki\", \"deepest well in NZ\" or \"wells on permit 38150\". Does not cover water bores, coal or mineral drill holes, production volumes, operators or the reports' contents."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "New Zealand Petroleum & Minerals, Ministry of Business, Innovation and Employment"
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
  thecolab.source_url: "https://www.nzpam.govt.nz/maps-geoscience/geodata-catalogue"
  thecolab.allowed_domains: "gis.nzpam.govt.nz,www.nzpam.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ petroleum wells

Every oil and gas well in the national catalogue since 1866, and a list of the reports held about them.

## Commands

```bash
python3 skills/nz-petroleum-wells/scripts/cli.py wells --name Mangahewa --limit 10
python3 skills/nz-petroleum-wells/scripts/cli.py wells --permit 381012 --sort name --json
python3 skills/nz-petroleum-wells/scripts/cli.py wells --since 2025-01-01
python3 skills/nz-petroleum-wells/scripts/cli.py wells --sort deepest --limit 5
python3 skills/nz-petroleum-wells/scripts/cli.py wells --near -39.066,174.313 --km 3 --format geojson
python3 skills/nz-petroleum-wells/scripts/cli.py reports --region "East Coast" --type "well report"
```

- `wells` filters: `--name` (well or field), `--permit`, `--status`, `--result`, `--purpose`, `--open yes|no`, `--since` (drilling
  started), `--near LAT,LON` with `--km`, and `--bbox minLon,minLat,maxLon,maxLat`. They combine.
- `reports` filters: `--title`, `--permit`, `--region`, `--type` and `--since` (work ended).
- 25 records come back at a time. `meta.total` is the full count and `meta.next_offset` gives the next `--offset`.

## Answering

- **"Not public" is not "dry" or "zero".** Recent wells usually have depth, status and result withheld. Say they are not public yet.
- **A field search can miss wells.** Few records carry a field name. Offshore Maui wells, for example, are called MA-02A or MB-05C.
  When `meta.same_permits` appears, search those permit numbers too.
- **A missing end date does not mean drilling continues.** The catalogue may just not have it yet.
- "Producing" is what the catalogue records. It is not a live reading.
- A row with `check` has something odd in the source, such as an end before the start. Pass that on.
- Depth is total depth in metres as published. The catalogue does not say here whether it is measured along the hole.
- For reports, the end date refers to the work covered. Reports can list multiple permits. Mention incomplete permit matches flagged in `meta.not_available`.
- Say when the data was retrieved and that it may be out of date.

## Not covered

- Permits, their expiry dates and applications: use `nz-mining-permits`. Daily gas production by field: use `nz-gas-market`.
- Queensland wells: use `qld-petroleum-wells`.
- Report authors, operators, summaries and files. People can open the
  [Geodata Catalogue](https://www.nzpam.govt.nz/maps-geoscience/geodata-catalogue) and search the well name or report number. That
  site checks visitors are human, so this skill does not link to single records.

## Terms

Crown copyright. NZP&M material may be [reproduced with attribution if accurate and not misleading](https://www.nzpam.govt.nz/about/copyright),
except where others hold rights, which can apply to reports. The
[catalogue page](https://www.nzpam.govt.nz/maps-geoscience/geodata-catalogue) calls it "a free, public service available to anyone,
anywhere" and gives no warranty of accuracy or completeness.

## Resources

- `scripts/cli.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` — layers, fields, traps and terms

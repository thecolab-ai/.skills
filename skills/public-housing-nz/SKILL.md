---
name: public-housing-nz
description: "New Zealand public (state/social) housing figures: how many people are on the housing register or wait-list, by council area, Auckland local board, priority A/B and bedrooms needed; the transfer register; emergency housing grants, spending and households, national or by council area. Also public housing stock (Kainga Ora and community housing providers), social housing tenancies, Accommodation Supplement, and the HUD Local Housing Statistics dashboard (rents, affordability, bonds, building consents). From the Ministry of Social Development and HUD. Use for state house waiting list, housing register, emergency housing or motel numbers, Kainga Ora homes. Not for applying for a house, a person's place on the list, or private rental listings. No API key."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Ministry of Housing and Urban Development, Ministry of Social Development and Stats NZ"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://catalogue.data.govt.nz"
  thecolab.allowed_domains: "catalogue.data.govt.nz,www.msd.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Public Housing NZ

## Overview

Read-only stdlib CLI over two sources: Ministry of Housing and Urban Development
(HUD) open data on data.govt.nz (CKAN at `catalogue.data.govt.nz`), and the housing
register and emergency housing workbooks on the Ministry of Social Development (MSD) site.
Every command supports `--json` for machine-readable output and a human-readable
default. No login, API key, browser automation, or cache state.

Covered data:

- Housing Register: monthly totals; quarterly by council area, Auckland local
  board, priority and bedrooms needed, with five years of history (MSD)
- Emergency housing: monthly national figures; quarterly by council area (MSD)
- Public housing stock by territorial authority and provider (Kainga Ora / CHP)
- Social housing tenancies (Income-Related Rent Subsidy + market rent) by TLA
- Accommodation Supplement recipients and total weekly spend by area
- Local Housing Statistics dashboard: affordability, rent burden, bonds,
  building consents, sales, census crowding, MSD figures, population, and the
  1-year change in the Housing Register
- CKAN catalogue discovery and server-side DataStore filtering

## Two totals with similar names

| Name | Counts | Nov 2026 |
|---|---|---|
| Housing Register | Eligible applicants who are **not** already in social housing | 19,035 |
| Transfer Register | People in social housing who are eligible to move | 5,421 |
| Social Housing Register | Both of the above together | 24,453 |

Name the one you quote. All area, priority and bedroom figures here are for the
**Housing Register** only.

## When to Use

- A user asks how many people are waiting for a state or social house, nationally
  or in one area, or how that has changed
- A user asks about emergency housing (motel) grants, spending or households
- A user asks about NZ public/social housing stock, Kainga Ora, or CHP homes
- A user wants social housing tenancy counts (IRRS + market rent) by district
- A user asks about the Accommodation Supplement (recipients, weekly cost)
- A user asks about housing affordability, rent burden, or the change in the
  housing register / social housing wait-list trend
- Another tool needs no-login, machine-readable HUD housing data as JSON

## Do not use this for

- Applying for housing, one person's place on the register, or how long they will wait
- Private, unpublished, or authenticated MSD/HUD data
- Redistributing the public extracts as a standalone dataset

## Commands

Run with:

```bash
python3 skills/public-housing-nz/scripts/cli.py <command> [flags]
```

- `register [--json]` - the three register totals for the newest month; `--trend` adds the earlier months
- `register --by priority|bedrooms|area [--type ta|auckland-board] [--trend] [--json]` - Housing Register breakdown, newest quarter
- `register --area NAME [--type ta|auckland-board] [--by priority|bedrooms] [--json]` - one area; without `--by` it includes the five-year series. The name must match, with or without "District" or "City"; a region such as Otago is refused
- `emergency-housing [--trend] [--json]` - national, newest month
- `emergency-housing --area NAME [--json]` - one council area, newest quarter
- `datasets [--query Q] [--limit N] [--json]` - list HUD housing datasets/resources via CKAN package_search (format + last-modified)
- `public-homes [--area AREA] [--provider KO|CHP] [--date YYYY-MM-DD] [--json]` - public housing stock; defaults to the latest as-at date
- `tenancies [--area TLA] [--date YYYY-MM-DD] [--json]` - social housing (IRRS + market rent) tenancies by TLA; defaults to latest date
- `accommodation-supplement [--area AREA] [--area-type TLA] [--date YYYY-MM-DD] [--json]` - AS recipients and weekly spend; defaults to latest date
- `local-stats [--area NAME] [--theme THEME] [--series SERIES] [--year YYYY] [--limit N] [--json]` - Local Housing Statistics dashboard rows
- `series [--json]` - list the distinct series and themes available in `local-stats`
- `query --resource sochouse|publichomes|as|local [--filter k=v ...] [--q TEXT] [--limit N] [--json]` - passthrough to CKAN `datastore_search` for server-side filtering

## Examples

```bash
python3 skills/public-housing-nz/scripts/cli.py register --json
python3 skills/public-housing-nz/scripts/cli.py register --area "Far North District" --by bedrooms --json
python3 skills/public-housing-nz/scripts/cli.py register --by priority --trend --json
python3 skills/public-housing-nz/scripts/cli.py register --by area --type auckland-board --json
python3 skills/public-housing-nz/scripts/cli.py emergency-housing --json
python3 skills/public-housing-nz/scripts/cli.py emergency-housing --area "Christchurch City" --json
python3 skills/public-housing-nz/scripts/cli.py datasets --json
python3 skills/public-housing-nz/scripts/cli.py public-homes --provider KO --json
python3 skills/public-housing-nz/scripts/cli.py tenancies --area "Invercargill City" --json
python3 skills/public-housing-nz/scripts/cli.py accommodation-supplement --area Ashburton --json
python3 skills/public-housing-nz/scripts/cli.py local-stats --series "Change in Housing Register" --json
python3 skills/public-housing-nz/scripts/cli.py local-stats --area "New Zealand" --theme Affordability --year 2024 --json
python3 skills/public-housing-nz/scripts/cli.py series --json
python3 skills/public-housing-nz/scripts/cli.py query --resource sochouse --filter TLA_Name="WHANGAREI DISTRICT" --json
```

## Resources

- CLI entrypoint: `scripts/cli.py`; MSD figures: `scripts/msd_housing.py` and `scripts/msd_workbook.py`
- Endpoint and dataset notes: `references/api-notes.md`

## Notes

- `register` and `emergency-housing` come from MSD; everything else comes from HUD
  on data.govt.nz. Name the right one and include the release URL. MSD's terms are
  [CC BY 4.0](https://www.msd.govt.nz/about-msd-and-our-work/tools/copyright-statement.html).
- MSD figures always show the month or quarter they are for (`as_at`). `"status":
  "suppressed"` means MSD hid a small number; never work it out from the total.
- MSD rounds counts at random to base 3, so parts may not add up to the total.
- data.govt.nz refuses file downloads from some networks; the MSD commands still work there.
- No API key, username, password, cookie, or browser session is required.
- `tenancies`, `public-homes`, and `accommodation-supplement` default to the
  latest as-at date in the file when `--date` is omitted.
- Suppressed values in the public-homes file appear as `s`; the CLI reports
  these rows as `null` and counts them under `suppressed_rows`.
- The `publichomes` resource is geolocated by numeric TLA code (its
  `Area_Name` is mostly codes, plus a "Not geolocated" rollup), so use
  `--provider` and `--date`; use `tenancies` for clean TLA-name social housing
  counts.
- `query` is a thin passthrough to CKAN `datastore_search`; CKAN returns dates
  as ISO datetimes (e.g. `2022-12-31T00:00:00`).
- Default output is human-readable; every command supports `--json`.
- Avoid high-volume polling; use date and area filters or the `query` passthrough.

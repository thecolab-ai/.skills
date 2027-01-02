---
name: nz-water-takes
description: "Find consented water takes (water permits, bores and river takes) near a point in New Zealand, and how much water the regional council says is allocated or left there. Covers Waikato, Bay of Plenty, Canterbury and Northland: take rate, volume, use, expiry date, aquifer or groundwater unit limits and river allocation. Use for questions like 'what water takes are consented near this farm', 'when do nearby irrigation consents expire' or 'is there groundwater left to allocate here'. Never returns consent holder names. Does not cover other regions, actual water use, today's irrigation bans (use nz-irrigation-restrictions) or whether a new consent would be granted."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato,bay-of-plenty,canterbury,northland"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Waikato, Bay of Plenty, Canterbury and Northland regional councils"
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
  thecolab.source_url: "https://gis.ecan.govt.nz/arcgis/rest/services/Public/Resource_Consents_Active/MapServer"
  thecolab.allowed_domains: "gis.ecan.govt.nz,services.arcgis.com,services1.arcgis.com,services2.arcgis.com"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Water Takes

## Commands

```bash
python3 skills/nz-water-takes/scripts/cli.py takes --council waikato --lat -37.9 --lon 175.6 --km 5
python3 skills/nz-water-takes/scripts/cli.py takes --council canterbury --lat -43.75 --lon 171.75 --km 3 --limit 50 --json
python3 skills/nz-water-takes/scripts/cli.py allocation --council bay-of-plenty --lat -37.8 --lon 176.35
python3 skills/nz-water-takes/scripts/cli.py allocation --council northland --lat -35.4 --lon 173.9 --km 1
python3 skills/nz-water-takes/scripts/cli.py coverage --json
```

Councils: `waikato`, `bay-of-plenty`, `canterbury`, `northland`. Points are
latitude and longitude in decimal degrees (WGS84).

- `takes` lists consented takes within `--km` (default 5, up to 25), nearest
  first. Every page is read before answering. If the full list cannot be read,
  the command fails instead of returning part of it.
- The place is checked against Stats NZ's council boundaries. A place outside the
  council's region is refused (exit 2) with the right council named. If the search
  circle crosses a boundary, an `INCOMPLETE` warning names the other regions: run
  the same command with each covered `--council` too, and tell the user which
  parts are missing. `meta.regions_in_range` is null if the check itself failed.
- `allocation` gives the published limit, allocated and remaining water for the
  unit the point sits in. For Northland rivers it lists reaches within `--km`.

## What each council publishes

| Council | Takes | Allocation |
|---|---|---|
| Waikato | Surface and groundwater | Aquifers in the regional plan table. No rivers |
| Bay of Plenty | Counted against surface water only. Most bores are missing | Groundwater units. No rivers |
| Canterbury | Surface and groundwater | Zone names only, so allocation is `unknown` |
| Northland | All types, no status or expiry date | Indicative groundwater and river figures, 2026 run |

## Reading the answer

- Each figure has the council's own number and unit (`published`) and a common
  one (`common`): l/s for rates, m3/day or m3/year for volumes.
- `common` is empty when the figure is 0, negative or not believable. A published
  0 often means nobody recorded it. Do not report it as "no water taken".
- Do not add up rates. Consents can share one limit.
- Allocation `state` is `unknown` when figures are missing or conflict, or when no
  unit covers the point. `reasons` says why.
- "Remaining" is not a right to take water. Send the user to the council.
- Only points the council marks as a granted consent are returned. Waikato also
  lists consents that are `Not yet commenced`: always give each point's `status`.
  The rest are
  counted in `meta.left_out_not_matched`: applications, inactive consents, and
  points whose status is blank or new. Do not say they are not consented.

## Privacy

Council layers hold holder names in ordinary-looking fields. This skill only
requests reviewed fields and only passes on reviewed words, so names, addresses
and free-text descriptions never appear. `text_values_withheld` counts what was
dropped. Do not look up holders from the results.

Consent numbers are left out because public registers link them to holders. Use
`--consent-numbers` only when the user needs to identify a specific consent.

## Terms

- Waikato: CC BY 4.0.
- Bay of Plenty: CC BY-ND 4.0. Do not distribute changed or derived versions.
- Canterbury: listed as CC BY 3.0 NZ, but the council's website terms allow
  only "personal, informational and non-commercial purposes".
- Northland: no reuse licence is stated. Ask before commercial use.

See `references/source-notes.md` for layers, units and licence links.
Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`.

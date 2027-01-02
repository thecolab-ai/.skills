---
name: nz-place
description: "Turn a New Zealand street address, official place name or lat/lon point into coordinates and area codes: territorial authority (council), regional council, ward, local or community board, meshblock, SA1, SA2, and general and Māori electorates. Use it first when another skill needs coordinates, an SA1 or SA2 code, a council or an electorate and you only have an address (geocoding, 'which council is this in', 'what SA2 is this address'). Lists every match when an address or name is ambiguous. Doesn't cover postcodes, businesses, overseas addresses or property owners."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Toitū Te Whenua LINZ and Stats NZ"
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
  thecolab.source_url: "https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/"
  thecolab.allowed_domains: "services.arcgis.com,services2.arcgis.com"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Place

Finds an address, an official place name or a point, and gives its coordinates and area codes.
Data comes from LINZ and Stats NZ. No key needed.

## Commands

```bash
python3 skills/nz-place/scripts/cli.py address "40 Gillies Avenue, Epsom" --json
python3 skills/nz-place/scripts/cli.py place "Whakapapa Village" --json
python3 skills/nz-place/scripts/cli.py point --lat -41.2907 --lon 174.7817 --json
```

- `address TEXT [--limit N] [--no-areas] [--json]`: street number and road, with a suburb, town or council if known.
- `place NAME [--limit N] [--no-areas] [--json]`: towns, suburbs, mountains, rivers and other names in the NZ Gazetteer.
- `point --lat LAT --lon LON [--json]`: areas at a WGS84 point. For the Chathams use `--lon=-176.56`.

## Reading the answer

- **Several matches:** `match_status` is `several_matches` and all are listed. Ask the user which one, then run `point` with
  its `lat` and `lon`. Don't choose for them. Area codes are only added when there is exactly one match.
- **No match:** look at `similar`. LINZ suburb names often differ from everyday ones. No match doesn't prove an address
  doesn't exist.
- **Two ways to read a number:** some councils write flat 2 at number 1 as "2 - 1 Green Street". When a number with a dash
  matches as a flat, a note says so: confirm it. If "12-16" exists both as a range and as flat 12 at 16, both are listed.
- **Two sets of SA1 and SA2:** use the **2023** codes for 2023 Census and NZDep2023 data, and the **2026** codes for
  current boundaries. Always say which year.
- **Boundary years:** meshblock, SA1, SA2, council, ward and boards are 2026; regional council is 2025; electorates are 2025.
- **Partial:** if `areas_status` is `partial`, say which boundary set could not be fetched.
- An SA2 name is not a suburb name: 40 Gillies Avenue is in Epsom but in the Newmarket SA2.
- A Gazetteer point is one spot in the feature, so a town or river can cross other areas.

## Not covered

Postcodes, businesses, most huts and buildings, overseas addresses, and property owners.
Parcels, titles and all addresses in a map area: `linz-data-service`. Council valuations: `property-rates-nz`.
Deprivation: `deprivation-nz point`.

## Source and terms

LINZ NZ Addresses and NZ Place Names, and Stats NZ geographic boundaries. All are
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): commercial use is allowed if you credit LINZ and Stats NZ.
Matching rules, layer dates and traps: `references/source-notes.md`.
Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).

---
name: nz-motiti-protection-areas
description: "Get the official boundaries and GPS reference points of the Motiti Protection Area in the Bay of Plenty: Ōtaiti (Astrolabe Reef), Okarapu, Brewis Shoal, Schooner Rocks and Motunau (Plate Island). Also names any of these areas mapped at a latitude and longitude. No fishing rules, permission decisions, navigation advice, marine reserves or other closures."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "Bay of Plenty Regional Council"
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
  thecolab.source_url: "https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/Regional_Coastal_Environment_Plan_Operative/FeatureServer/128"
  thecolab.allowed_domains: "services1.arcgis.com,www.boprc.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Motiti Protection Area boundaries

The three areas in the Bay of Plenty Regional Council's operative coastal plan, with the GPS reference points the council publishes for them: MPA1 Ōtaiti (Astrolabe Reef), Okarapu and Brewis Shoal, MPA2 Schooner Rocks and MPA3 Motunau (Plate Island).

```bash
python3 scripts/cli.py
python3 scripts/cli.py --area "Astrolabe Reef" --json
python3 scripts/cli.py --area schooner
python3 scripts/cli.py --lat -37.54 --lon 176.42
python3 scripts/cli.py --bbox 176.5,-37.7,176.6,-37.6 --json
python3 scripts/cli.py --area MPA3 --format geojson
```

- `--area` takes a name or ID, with or without macrons. An unknown name is an error that lists the three areas.
- `--lat` and `--lon` (WGS84) name the area whose mapped polygon covers that place. An empty answer means none of the three does. Other closures and fishing rules can still apply there.
- `--bbox` is west,south,east,north and returns any area that touches the box, whole.

## Use the answer carefully

- Quote coordinates exactly as published. Each point has degrees and decimal minutes, decimal degrees, degrees-minutes-seconds and NZTM. Points are numbered around each area.
- Never draw your own boundary by joining the points. For the boundary, use the GeoJSON polygon.
- This is a map lookup. Do not say whether someone may fish, dive or anchor, and do not use it for navigation. The rules are on the [council's page](https://www.boprc.govt.nz/environment/coast-and-ocean/motiti-protection-area/), which says taking marine life is generally prohibited in all three areas and explains the customary fishing exception. Give that link with any answer.
- The areas have been operative since 11 August 2021 (`meta.plan_layer`). `meta.latest_data` is only the last edit to the map layer, in New Zealand time.
- If `meta.partial` is true, say what is missing from `meta.notes` and `meta.skipped`.

Data: [Regional Coastal Environment Plan Operative](https://www.arcgis.com/home/item.html?id=e0bdc01f33064784a16998f66060206d), CC BY-ND 4.0. Commercial use is allowed. Credit Bay of Plenty Regional Council and do not alter the features. Marine reserves are a separate layer, see `nz-marine-reserves`.

[Source notes](references/source-notes.md) covers fields and checks. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for two live lookups.

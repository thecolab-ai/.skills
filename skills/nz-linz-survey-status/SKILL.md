---
name: nz-linz-survey-status
description: "Find when new aerial photos or LiDAR are due for a New Zealand place and how old the published imagery is, from LINZ's survey status maps. Answers \"when will there be new aerial imagery for Blenheim\", \"how old are the aerial photos of my property\", \"is LiDAR available or coming for Marlborough\", with flight dates, expected release quarter, resolution and licensor. Does not download imagery, tiles or point clouds, and does not cover satellite, Google or council web maps."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Toitū Te Whenua Land Information New Zealand"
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
  thecolab.source_url: "https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/NZ_Imagery_Survey_Status_View/FeatureServer/0"
  thecolab.allowed_domains: "services.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ LINZ Survey Status

Aerial imagery and LiDAR surveys listed by Toitū Te Whenua Land Information New
Zealand (LINZ): contracted, in progress and already published.

```bash
python3 scripts/cli.py --at -41.51,173.96
python3 scripts/cli.py --at -41.51,173.96 --kind lidar --json
python3 scripts/cli.py --name Canterbury --kind projects
python3 scripts/cli.py --name "Hawke's Bay" --limit 10 --json
```

`--at LAT,LON` gives every survey whose mapped area covers a WGS84 point. Find the
coordinates of an address with another skill, such as `nz-place`. `--name` matches
the start of words in the published survey name. `--kind` is one of:

| Kind | `source` in the record | What it lists |
|---|---|---|
| `projects` | `imagery-projects` | Contracted photo projects, `In progress` or `Published`, with an expected release quarter |
| `imagery` | `published-imagery` | Published photo surveys, newest flight first |
| `lidar` | `lidar` | LiDAR surveys, `Available` or `In Progress` |

## Reading the answer

- The age of a photo is its flight dates, `flown_from` and `flown_to`, not the release
  date or `meta.latest_data`. Several surveys can cover one place. The newest rural
  photo can be older than the newest urban one, and which of them a web map shows is
  not stated here.
- `expected_release` is LINZ's estimate, copied as published. It can already be past,
  and null means that none is stated.
- `ground_sample_distance_m` is metres per pixel. `point_density` is the published
  text. "Target" means it is not yet measured.
- A place with no project listed may still be planned. An empty list from one source
  says so in `meta.notes`.
- If `meta.partial` is true, or a source has `failed`, say what is missing.

Credit "Toitū Te Whenua Land Information New Zealand, CC BY 4.0" and the `licensor` of
each survey ([LINZ attribution guide](https://www.linz.govt.nz/products-services/data/licensing-and-using-data/attributing-elevation-or-aerial-imagery-data)).
For tiles and downloads use `nz-stac`. Layers, traps and failure codes are in
[source notes](references/source-notes.md). `scripts/arcgis.py` does the fetching.

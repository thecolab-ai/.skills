---
name: nz-local-road-surfaces
description: "Look up which parts of a New Zealand council road are unsealed (gravel, metal) or sealed, and how wide each section is, from the road records councils supply to NZTA. Answers \"is Waikaremoana Road sealed all the way\", \"which roads in Gore District are gravel\", \"how wide is this rural road\", with metres along the road, start and end points and the date of each record. Not every council is included. Not for road closures, current condition, state highways, roadworks, weight limits or whether a road suits your vehicle."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "NZ Transport Agency Waka Kotahi"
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
  thecolab.source_url: "https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/National_Road_Centreline_Road_Controlling_Authority_data/FeatureServer/0"
  thecolab.allowed_domains: "services.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Local Road Surfaces

Surface and width of council road sections, from NZTA's
[national road controlling authority dataset](https://www.arcgis.com/home/item.html?id=4b6d67464e6a4dbab432d6c82c0d6d60).
Councils supply the records and NZTA refreshes the dataset monthly.

```bash
python3 scripts/cli.py --road "Waikaremoana Road" --council Whakatane
python3 scripts/cli.py --road "Waikaremoana Road" --surface unsealed --json
python3 scripts/cli.py --council Gore --surface unsealed --limit 100 --json
python3 scripts/cli.py --near -38.62,176.97 --radius-m 2000
python3 scripts/cli.py --bbox 176.95,-38.63,176.99,-38.61 --format geojson
```

- Give at least one of `--road`, `--council`, `--near LAT,LON` or `--bbox`.
- Names match whole words in any case, and `Rd` matches `Road`. Add `--council` for a
  common name. The answer lists `matched_road_names`.
- `--surface` takes a published value. An unknown surface or council is an error that
  lists the published ones.

| Published surface | Plain meaning |
|---|---|
| `Unsealed` | Gravel, metal or dirt |
| `Thin Surfaced Flexible` | Sealed: chipseal or thin asphalt |
| `Structural Asphaltic Concrete` | Sealed: thick asphalt |
| `Concrete`, `Bridge` | As named |

## Reading the answer

- `from_m` and `to_m` are metres along the road from its start. To say whether a road
  is sealed all the way, read every section, and check `meta.partial` first.
- `width_m` is the width of the carriageway in metres, not a safe vehicle width.
- `record_modified` is when the council last changed that record. Some are years old.
  Give it with the surface.
- **Not every council is included.** Auckland, Christchurch and Dunedin are among those
  missing on 30 December 2026. A council that is not listed gives an error, not an
  empty answer.
- A road that is not listed can still exist. The answer says which it is: no such name
  in the dataset, or no section with the asked surface.
- `managed_by` is the source's label. Private roads, reserves and walkways are included.
- State highways are left out and counted in `meta.highway_sections_left_out`. Use
  `--include-highways` to see them.
- `--near` and `--bbox` test the start and end points of sections only.

Credit "Waka Kotahi NZ Transport Agency, CC BY 4.0" and the council. For closures use
`nz-road-closures`. Traps and failure codes are in
[source notes](references/source-notes.md). `scripts/arcgis.py` does the fetching.

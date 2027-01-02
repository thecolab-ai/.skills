---
name: nz-camping-dog-rules
description: "Look up the published freedom camping areas and dog control areas at a map point in New Zealand, in the council's own rule words, with the bylaw link and data date. Use for freedom camping rules or bans at a spot, self-contained restrictions, dog on-lead, off-lead, exercise or prohibited areas, and dog rules on a beach or park. Camping covers Department of Conservation sites everywhere plus Christchurch, Taupō, Hurunui, Gisborne and Waitaki; dogs cover 11 councils. Says no map found elsewhere. Needs latitude and longitude. Does not decide whether camping or dogs are allowed, and does not list campgrounds."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "New Zealand councils, Department of Conservation and Stats NZ"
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
  thecolab.source_url: "https://services2.arcgis.com/vKb0s8tBIA3bdocZ/arcgis/rest/services/Territorial_Authority_Local_Board_2026/FeatureServer/0"
  thecolab.allowed_domains: "ccc.govt.nz,gis.adc.govt.nz,gis.ccc.govt.nz,gisservices.waimakariri.govt.nz,services.arcgis.com,services1.arcgis.com,services2.arcgis.com,services5.arcgis.com,services6.arcgis.com,services7.arcgis.com,services9.arcgis.com,storage.googleapis.com,www.ashburtondc.govt.nz,www.doc.govt.nz,www.fndc.govt.nz,www.gdc.govt.nz,www.hurunui.govt.nz,www.pncc.govt.nz,www.taupodc.govt.nz,www.waimakariri.govt.nz,www.waipadc.govt.nz,www.waitaki.govt.nz,www.whakatane.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Camping and Dog Rules

What a council or the Department of Conservation (DOC) has mapped at one point: the area name, the rule in its own words, the bylaw link and the data date.

## Commands

```bash
python3 skills/nz-camping-dog-rules/scripts/cli.py camping --lat -43.628 --lon 172.727 --json
python3 skills/nz-camping-dog-rules/scripts/cli.py dogs --lat -43.507 --lon 172.733 --within 200 --json
python3 skills/nz-camping-dog-rules/scripts/cli.py coverage --json
```

Give a WGS84 latitude and longitude. For a place name, get coordinates from `osm-nz` or another place skill first, and check you have the right place. `--within` (up to 2000 metres) also lists nearby areas, including those of a council across the boundary.

## Rules for using the answer

- **Never tell the user they can camp, or that dogs are allowed.** Quote the `rule` and `details`, name the area, and give the bylaw link and date. The user decides.
- Several areas can cover one point. Report them all.
- `match: at_point` covers the point. `match: nearby` does not. Say so. A `point_note` says how the point sits against the council boundaries: quote it word for word. It does not cancel a separate `at_point` rule.
- If `cites_replaced_bylaw` is true, the area names an older bylaw. Prefer areas that cite the newer one, and say the older one is still on the map.
- `map_check` compares the map with the bylaw in force on the date shown. If it is `may_be_out_of_date`, tell the user why and send them to the bylaw.
- `source_description` is the map owner's own text and can hold general rules, such as Hurunui's two-night limit.

| `status` | Meaning |
|---|---|
| `areas_found` | One or more mapped areas cover the point. |
| `no_area_at_point` | The map was read and shows nothing here. Other rules may still apply. |
| `no_map_found` | This skill has no map for this council. Say "no map found". |
| `source_failed` | The map could not be read. The rules are unknown, not absent. |

`camping` always checks DOC as well as the council. DOC's map does not say whether the point is on conservation land.

## Limits

- Coverage: camping for DOC, Christchurch, Taupō, Hurunui, Gisborne and Waitaki. Dogs for Christchurch, Taupō, Palmerston North, Whakatāne, Hamilton, Waitaki, Waipā, Far North, Ashburton, Waimakariri and Gisborne.
- Signs, temporary closures, regional parks, private land and DOC dog rules are not checked.
- Beaches below the tide line are outside every council boundary, so councils within 2 km are checked and `point_note` says so.
- For DOC campsites, use `doc-nz`.

Sources, licences and maps left out: `references/source-notes.md`. Tests: `scripts/test_contract.py` and `scripts/smoke_test.py`.

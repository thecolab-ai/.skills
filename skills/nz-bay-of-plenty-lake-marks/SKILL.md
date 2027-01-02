---
name: nz-bay-of-plenty-lake-marks
description: "Find the buoys, beacons and poles, and the water ski access lanes, water ski areas and personal water craft (jet ski) areas, that Bay of Plenty Regional Council maps at a place: the Rotorua lakes, Tauranga and Ohiwa harbours and the coast. Search by coordinates, lake, bay or type of mark. No speed limits or bylaw rulings, navigation advice, boat ramps, swimming water quality or lakes outside the Bay of Plenty."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "transport"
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
  thecolab.source_url: "https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/MaritimeNavigationalAidAccela/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bay of Plenty marks and ski areas

Buoys, beacons and poles, and the water ski and personal water craft (jet ski) areas, on Bay of Plenty Regional Council's maps. Covers the Rotorua lakes, the harbours and the coast.

```bash
python3 scripts/cli.py marks --lat -38.03 --lon 176.40
python3 scripts/cli.py marks --type "5 knot" --bbox 176.2,-38.15,176.35,-38 --json
python3 scripts/cli.py marks --text hinehopu --type "ski lane"
python3 scripts/cli.py areas --location "Lake Tarawera"
python3 scripts/cli.py areas --lat -38.04 --lon 176.36 --json
python3 scripts/cli.py areas --type "jet ski"
python3 scripts/cli.py areas --location "Lake Tikitapu" --format geojson
```

- `marks` with `--lat` and `--lon` (WGS84) lists the nearest first, within 1 km unless `--radius-km` says otherwise. `--type` matches words in the council's type, and an unknown type lists them all.
- `--text` searches the ID and description. Those name bays and channels, and seldom the lake, so use coordinates or `--bbox` (west,south,east,north) for a whole lake.
- `areas` with `--lat` and `--lon` lists only areas that cover that point. Add `--radius-km` for areas nearby. An unknown `--location` is an error that lists every mapped place.
- 50 records print unless `--limit` says otherwise. `meta.matched` is the full number and `--offset` reads on.

## Read the answer correctly

- `mark_type` is the council's own label. Its letters give the colour bands, such as G green, R red, Y yellow, W white, B black and O orange. "BOB" is black, orange, black. "Light" means the mark is lit.
- `mark_id` repeats, so use `object_id` to tell marks apart. A description starting "Formerly" is an old name.
- This is a map, not a chart. Marks can be moved, missing or unlit. Do not use it to navigate, and do not call a place safe.
- Areas come from the council's 2010 navigation bylaw, updated in 2016. Report the label. Do not say what is allowed there, or that no area means no rules. Refer people to the council's harbourmaster for rules and speed limits.
- `meta.latest_data` is the last edit to the whole layer, in New Zealand time, not a check of one mark.
- If `meta.partial` is true, say what is missing from `meta.notes` and `meta.skipped`.

Data: [marks](https://www.arcgis.com/home/item.html?id=daf47a7d2fc845c78b639ba328e2d056) and [areas](https://www.arcgis.com/home/item.html?id=c81ad308d65d4949a6e9bb229bf10188), both CC BY-ND 4.0. Commercial use is allowed. Credit Bay of Plenty Regional Council and do not alter the features. For ramps use `bay-of-plenty-boat-ramps`.

[Source notes](references/source-notes.md) covers fields and checks. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for two live lookups.

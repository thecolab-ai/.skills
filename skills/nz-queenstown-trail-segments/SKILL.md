---
name: nz-queenstown-trail-segments
description: "Look up how wide a Queenstown Lakes walking or cycling trail is, what it is surfaced with, how long each section is and what cycling grade the council records. Covers council-managed tracks in Queenstown, Wānaka, Arrowtown, Hāwea and nearby, such as the Kawarau Gorge, Twin Rivers and Wharehuanui trails and bike park runs. No trail closures, conditions, safety, accessibility ratings, route planning or DOC tracks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "outdoors"
  thecolab.source_owner: "Queenstown Lakes District Council"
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
  thecolab.source_url: "https://services1.arcgis.com/9YyqaQtDdDR8tupG/ArcGIS/rest/services/QLDC_Parks_Assets/FeatureServer/26"
  thecolab.allowed_domains: "services1.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queenstown Lakes trail sections

Width, surface, length and cycling grade of each track section in the Queenstown Lakes District Council parks register. One named trail is usually several sections with different widths and surfaces, so give the sections, not one figure for the trail.

```bash
python3 scripts/cli.py segments --trail "Kawarau Gorge Trail"
python3 scripts/cli.py segments --trail "Twin Rivers" --surface metalled --json
python3 scripts/cli.py segments --locality Wanaka --grade walking --limit 20
python3 scripts/cli.py segments --lat -45.0335 --lon 168.6600 --radius-km 1
python3 scripts/cli.py segments --bbox 168.65,-45.04,168.67,-45.02 --limit 5 --format geojson
python3 scripts/cli.py trails --trail lake
```

- `--trail` matches words in the trail or site name, `--locality` the suburb, town or ward. Macrons and case do not matter. Use `trails` first when a name finds nothing.
- `--grade` takes 1 to 6 or `walking`. `--surface` takes the council's words. An unknown grade or surface is an error that lists the valid ones.
- `--lat`/`--lon` with `--radius-km` (default 2) and `--bbox` (west,south,east,north) use WGS84 and return every section that touches the area. GeoJSON gives full lines, including parts outside the box.
- 50 sections are printed unless `--limit` says otherwise. `meta.matched` is the full number and `meta.notes` says when there are more.

## Read the answer correctly

- `average_width_m` is the recorded average. It is not the narrowest point and says nothing about wheelchairs, prams or passing room.
- `null` means the council has not recorded it. Many sections have no cycle grade. Never read that as unsuitable or as easy.
- `flags` names unusable entries, such as widths of 0 m or 2,000 m, which are withheld.
- `register_operating_field` is a maintenance field, not a live closure notice. Never tell someone a trail is open from it. Site names are council labels, not official reserve names.
- Only sections marked in use are listed. Tracks the council does not look after, including most DOC tracks, are missing, and the sections do not add up to a whole Queenstown Trail ride.
- `latest_data` is the last edit to the whole layer and `record_edited` the last edit to that record, both New Zealand time. Neither is a field check.
- If `meta.partial` is true, say what is missing from `meta.notes` and `meta.skipped`.

Data: [QLDC Parks Assets](https://www.arcgis.com/home/item.html?id=ee6454c046504704a2cd64706850416b), CC BY 4.0. Keep the credit in `meta.licence` and say what you changed. The council publishes it "for Operational and Maintenance purposes only". [Source notes](references/source-notes.md) has the fields and checks. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for two live lookups.

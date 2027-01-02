---
name: nz-highway-renewals
description: "List the New Zealand state highway sections that NZTA plans to reseal, resurface or rebuild in its current three-year forward works programme. Answers \"is SH35 getting resurfaced near Gisborne\", \"which bits of State Highway 1 are due for new asphalt in 2027/28\", \"planned chip sealing in Southland\", with financial year, treatment, lane and position. Indicative years only. Not for current roadworks, closures, detours, exact dates, new roads or council roads."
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
  thecolab.source_url: "https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/ForwardWorks_ProgrammeDetails_view/FeatureServer/0"
  thecolab.allowed_domains: "services.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Highway Renewals

Planned chipseal, asphalt and pavement rehabilitation on state highways, from the
[NZTA Forward Works programme](https://www.arcgis.com/home/item.html?id=22682afc25574d56afb3ac24f1df49da),
which covers three financial years and is refreshed monthly.

```bash
python3 scripts/cli.py --highway 35 --limit 20
python3 scripts/cli.py --highway 1 --year 2027/28 --treatment asphalt --json
python3 scripts/cli.py --network Tairawhiti --limit 200 --json
python3 scripts/cli.py --near -38.668,178.02 --radius-m 3000
python3 scripts/cli.py --bbox 177.99,-38.68,178.06,-38.63 --format geojson
```

- Give at least one of `--highway`, `--network`, `--near LAT,LON` or `--bbox`.
  `--year` and `--treatment` narrow the answer. An unknown value is an error that
  lists the published ones.
- `--highway 1` means 1N and 1S. `25` and `25A` are different highways.
- For a town, use `--near` with its WGS84 coordinates. `--network` is an NZTA
  maintenance area, not a region or council.

## Reading the answer

- These are indicative programme years, 1 July to 30 June. The source gives no
  construction dates, traffic closures or detours. Do not infer them.
- Position is metres from a reference station: `RS 327, 2610 to 3072 m`. Use
  `map_box` (WGS84) or GeoJSON to show where that is.
- `lane` is the published code. `All` is every lane, `L1` or `R2` one lane.
  `total_lane_length_m` adds the lanes together, so it can exceed the road length.
- Neighbouring sections and lanes are separate records, and a `section_id` repeats.
  Do not count records as separate projects.
- An empty answer means nothing of this kind is in the programme. Pothole repairs,
  other maintenance and new roads are not covered.
- If `meta.partial` is true, say so. `meta.notes` gives the reason and next page.
- Say when the data was retrieved and that it may now be out of date: NZTA's terms
  ask for both. `loaded` is the date the programme was loaded.

For work under way and closures use `nz-road-closures` or `nzta-highway-info`. Terms,
fields and failure codes are in [source notes](references/source-notes.md).
`scripts/arcgis.py` does the fetching and checking.

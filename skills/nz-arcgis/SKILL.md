---
name: nz-arcgis
description: "Look up New Zealand government and council map data (ArcGIS), including at one latitude and longitude. Use for: what land use, river, farm nutrient zone, contaminated land (HAIL), dog area, public toilet, drinking fountain, tsunami zone, fire season, water take, resource or building consent, district plan zone, bin day or road closure is here; official place names and their meaning; climate projections at a point; and counts, sums or top-N by group, such as electric vehicles by council. Covers regional and district councils (including Tasman and Porirua), MPI, NEMA, FENZ, LINZ, DOC, MfE, NZTA and Auckland, Wellington, Christchurch, Dunedin and Hamilton assets. Returns source rows as JSON, GeoJSON or CSV, including consent holder and applicant names where the publisher shows them. Gives no safety, legal or consent advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "New Zealand public-sector and utility ArcGIS publishers"
  thecolab.source_type: "mixed"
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
  thecolab.source_url: "https://services1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services"
  thecolab.allowed_domains: "apps.dunedin.govt.nz,arcgis.mfe.govt.nz,geospatial.mpi.govt.nz,gis.adc.govt.nz,gis.ccc.govt.nz,gis.cluthadc.govt.nz,gis.ecan.govt.nz,gis.gns.cri.nz,gis.hbrc.govt.nz,gis.marlborough.govt.nz,gis.rdc.govt.nz,gis.selwyn.govt.nz,gis.wcc.govt.nz,gis1.ecan.govt.nz,gispublic.tasman.govt.nz,gisservices.waimakariri.govt.nz,mahere.at.govt.nz,mapping.gw.govt.nz,mapping1.gw.govt.nz,maps.es.govt.nz,maps.herengaanuku.govt.nz,maps.poriruacity.govt.nz,mapspublic.aklc.govt.nz,mapspublic.aucklandcouncil.govt.nz,seasketch.doc.govt.nz,services-ap1.arcgis.com,services.arcgis.com,services1.arcgis.com,services2.arcgis.com,services3.arcgis.com,services5.arcgis.com,services6.arcgis.com,services7.arcgis.com,services9.arcgis.com,tiledimageservices1.arcgis.com,tiles.arcgis.com,utility.arcgis.com,wslgis.water.co.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ ArcGIS

Use `scripts/cli.py` to discover public ArcGIS REST services from verified New Zealand publishers, inspect layers and extract bounded spatial records. Python 3.10+, stdlib only; keyless and read-only.

## Workflow

**A place:** use `at PRESET --lat LAT --lon LON`. `presets` lists them: `rural-land`, `farm-rule-zones`, `toilets-fountains`, `dog-areas`, `contaminated-land`. `at` also takes any layer URL. For an official place name and its origin, use `places NAME` (macrons optional).

**A topic:** `layers --curated reviewed --topic "water takes"` lists checked layers with licence, coverage and caveats. Other topics include flood, liquefaction, resource consents, building consents, district plan zones, bin days, road closures, freedom camping, tsunami, fire restrictions, fishing rules and vehicle fleet. [references/layers-reviewed.md](references/layers-reviewed.md) has the full table.

**A total:** `stats LAYER --group-by FIELD` counts on the server, so size is no limit. Add `--sum FIELD` for number fields.

**Anything else:**

1. Run `orgs` to select a publisher and inspect its verified roots.
2. Use `services ORG` then `layers ORG SERVICE` to discover layer URLs. A service name includes its server type, such as `PJ_Roadworks_MS/FeatureServer`. Enterprise services on another root use their full allowlisted HTTPS URL.
3. For Auckland hackathon data, use `layers --curated akl --problem F1` or read [references/layers-auckland.md](references/layers-auckland.md). Names, A/B grades, problem tags, licences and caveats are machine-readable in [references/layers-auckland.json](references/layers-auckland.json).
   Use `layers --curated nz --publisher dcc` for the wider selection; [references/layers-nz.md](references/layers-nz.md) and [references/layers-nz.json](references/layers-nz.json) document the additional council layers, Flooded NZ and PC120 services. `--publisher` filters any curated selection by organisation code.
4. Run `describe LAYER_URL` before choosing fields or an attribute filter; it includes fields, geometry type, record count and the upstream editing timestamp when published.
   Problem tags: F1 flooding/flow paths; T1 congestion; T2 near-miss safety; T3 incidents/roadworks; W1 construction and demolition materials; W2 reuse/repair/recycling; W3 illegal dumping.

5. Use `count` to size a selection, then `query` with a point, a WGS84 bbox or `--where`, and a small limit. Preserve the layer caveats when interpreting an extract.

## Reading an answer at a point

Every point answer carries `point_status`. Never merge these in a reply:

| `point_status` | Meaning |
|---|---|
| `feature_found` / `value_found` | Something is mapped here |
| `no_feature_at_point` / `no_value_at_point` | The layer covers this place and has nothing here. Not proof of no hazard, rule or restriction |
| `outside_coverage` | This publisher does not map this place. Say nobody was checked, not that nothing was found |
| `coverage_unknown` | The layer returned nothing, and it may not map this place, or not all of the search circle. Flood and liquefaction maps answer this way, because they show only what was modelled or assessed. Any unreviewed layer says this inside its own rectangle, because a rectangle does not show gaps. Say it is not known, never that nothing is there. `at` sets `complete: false` |
| `request_failed` | No answer. Also used when a layer returned nothing and its coverage could not be checked |

With `--distance`, `circle_fully_covered: false` means part of the circle belongs to another council or is marked not mapped, even when something was found; `null` means that check failed, or the layer is known to map only part of its area. `note` says why. Pass it on.

`coverage_basis` says how coverage was checked: council boundary, the publisher's own "not mapped" area, or only the layer's rectangle. In a preset, one failed layer sets `complete: false` and the others still answer; if all fail, the command fails.

## Fields, reviews and what stays out

- Every field a publisher serves openly is returned, including consent holder, applicant, owner and officer names. `--fields`, `--where`, `--group-by` and `--sum` may use any of them.
- Reviewed layers ([references/reviewed-layers.json](references/reviewed-layers.json)) add topic, licence, coverage and caveats, and `reviewed: true`. Any other layer on an allowlisted publisher still answers, with `reviewed: false` and `review_note`: "not reviewed: check the layer's own terms and coverage". Pass that note on.
- Consent rows repeat: one Canterbury groundwater consent fills up to 624 rows. Reviewed consent layers say so in `repeated_rows`, and `--sum` exits 7 (`sum_would_double_count`) where it would add one volume many times. An unreviewed consent or permit layer carries a warning that rows can repeat: count rows, not consents.
- Withheld: VIN, chassis and engine numbers, on every layer (named in `withheld_fields`; asking for or filtering on them exits 2). Flooded NZ returns only its observation fields, because the council describes the public's submissions as private.
- Refused before any request (exit 7, reason `excluded_source`): cemetery and burial records; Whakatāne freedom camping (marked for council staff); Tasman services marked "View only, download not available". NEMA is limited to its tsunami map; its alert feed is for internal use. Folders that answer "Token Required" are reported as failed and never read: no logins.
- robots.txt on Tasman's (`gispublic.tasman.govt.nz`) and Porirua's (`maps.poriruacity.govt.nz`) map servers disallows automated access; check that your use is allowed. Answers from those hosts carry `robots_note`. Keep to one bounded request set per question. Tasman answers only from New Zealand addresses.

## Commands

```bash
python3 skills/nz-arcgis/scripts/cli.py presets --json
python3 skills/nz-arcgis/scripts/cli.py at rural-land --lat -37.97 --lon 175.42 --json
python3 skills/nz-arcgis/scripts/cli.py at farm-rule-zones --lat -43.9 --lon 171.75 --json
python3 skills/nz-arcgis/scripts/cli.py at toilets-fountains --lat -41.29 --lon 174.78 --distance 300 --json
python3 skills/nz-arcgis/scripts/cli.py at https://services5.arcgis.com/cJn6oR1QqErYBL5d/arcgis/rest/services/Aotearoa_Tsunami_Evac_Zones/FeatureServer/117 --lat -41.2268 --lon 174.8706 --json
python3 skills/nz-arcgis/scripts/cli.py places Taupo --limit 3 --json
python3 skills/nz-arcgis/scripts/cli.py layers --curated reviewed --topic "water takes" --json
python3 skills/nz-arcgis/scripts/cli.py query https://gis.ecan.govt.nz/arcgis/rest/services/Public/Resource_Consents_Active/MapServer/14 --lat -43.75 --lon 171.75 --distance 10000 --limit 5 --format csv
python3 skills/nz-arcgis/scripts/cli.py query https://gis.ecan.govt.nz/arcgis/rest/services/Public/Resource_Consents_Active/MapServer/4 --fields ConsentNo,HolderName,MaxRate --limit 1 --json
python3 skills/nz-arcgis/scripts/cli.py query https://maps.poriruacity.govt.nz/server/rest/services/Hazards/Flood_Hazards/MapServer/1 --limit 1 --format csv
python3 skills/nz-arcgis/scripts/cli.py stats https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/MVR_Mar26/FeatureServer/0 --where "MOTIVE_POWER='ELECTRIC'" --group-by TLA --top 5 --json
python3 skills/nz-arcgis/scripts/cli.py identify https://arcgis.mfe.govt.nz/image/rest/services/Unrestricted/MfE_CMIP6_NZ_Climate_Projections/ImageServer --lat -43.9 --lon 171.7 --where "variable_name='FD' AND scenario='ssp245' AND future_period='fp2041-2060' AND annual_or_season='ANN' AND data_type='change_data'" --json
python3 skills/nz-arcgis/scripts/cli.py orgs --json
python3 skills/nz-arcgis/scripts/cli.py services at --json
python3 skills/nz-arcgis/scripts/cli.py layers at PJ_Roadworks_MS/FeatureServer --json
python3 skills/nz-arcgis/scripts/cli.py layers --curated akl --problem F1 --json
python3 skills/nz-arcgis/scripts/cli.py layers --curated nz --publisher ccc --json
python3 skills/nz-arcgis/scripts/cli.py services hcc --root 0 --max-requests 1 --json
python3 skills/nz-arcgis/scripts/cli.py count https://apps.dunedin.govt.nz/arcgis/rest/services/Public/Search/FeatureServer/0 --json
python3 skills/nz-arcgis/scripts/cli.py describe https://tiles.arcgis.com/tiles/n4yPwebTjJCmXB6W/arcgis/rest/services/PC120Revised_PROD_Precincts/MapServer --json
python3 skills/nz-arcgis/scripts/cli.py query https://gis.ccc.govt.nz/server/rest/services/OpenData/Structure/FeatureServer/2 --bbox 172.635,-43.535,172.64,-43.53 --fields FenceID,Height --limit 5 --format geojson
python3 skills/nz-arcgis/scripts/cli.py query https://services-ap1.arcgis.com/eqbFSejuTufXDr0E/arcgis/rest/services/flooded_nz_gdb_v2_202603181308/FeatureServer/0 --fields objectid,obs_date,impact,obs_depth,obs_depth_v2,historic --limit 5 --json
python3 skills/nz-arcgis/scripts/cli.py search stormwater --org akl --root 0 --max-services 20 --json
python3 skills/nz-arcgis/scripts/cli.py describe https://services2.arcgis.com/JkPEgZJGxhSjYOo0/arcgis/rest/services/PJ_Roadworks_MS/FeatureServer/0 --json
python3 skills/nz-arcgis/scripts/cli.py count https://services2.arcgis.com/JkPEgZJGxhSjYOo0/arcgis/rest/services/PJ_Roadworks_MS/FeatureServer/0 --json
python3 skills/nz-arcgis/scripts/cli.py query https://services2.arcgis.com/JkPEgZJGxhSjYOo0/arcgis/rest/services/PJ_Roadworks_MS/FeatureServer/0 --bbox 174.738,-36.895,174.741,-36.888 --limit 5 --format geojson --json
python3 skills/nz-arcgis/scripts/cli.py query https://services1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services/Stormwater_Pipe/FeatureServer/0 --bbox 174.919,-37.024,174.922,-37.021 --fields OBJECTID --limit 5 --format csv
```

- Every command accepts `--json`: `{"meta": {...}, "results": [...]}`. GeoJSON has a `meta` foreign member. Provenance includes source URL, publisher, UTC retrieval time, licence when known and `latest_data` when editingInfo.lastEditDate exists. Cached catalogue timestamps are retained. Unknown licence notes are separate from reuse terms. Errors use stdout with empty results and standard error code/type/message; human errors use stderr.
- `query`, `count`, `stats` and `at` take `--lat`/`--lon` with optional `--distance` in metres (1 to 50,000). An exact point needs a polygon layer; point and line layers need a distance. The search area is a polygon that encloses the circle (at most 0.4% wider). Results are not sorted by distance. `at` returns 20 features per layer unless `--limit` is raised, with `matched_count` and `truncated`; `complete` is false when any layer failed or shows fewer than it matched.
- `stats` returns the largest groups first (`--top`, default 50) with `group_count`, `matched_count` and `truncated`; `incomplete` means the server cut its own group list. A blank group is `null`. `--sum` is refused (exit 7) where one consent fills many rows, because volumes would be counted many times. Its default timeout is 45 seconds.
- `identify` reads an ImageServer at one point: one row per raster, with its value and attributes. Filter mosaics with `--where`; `describe` lists the attributes. The climate projections use `scenario` ssp126, ssp245 or ssp370, `annual_or_season` such as ANN, and two baselines in `base_period`.
- `query` accepts `--where` (default `1=1`), `--fields` (default `*`: every field except vehicle identifiers), WGS84 `--bbox`, `--limit` (default 100, maximum 10,000) and `--format json|geojson|csv`. On every layer `--where` must be one read-only filter of fields, literals, operators and functions: subqueries, statements, comments, semicolons, quoted or dotted names and unclosed strings exit 2 before connecting. Flooded NZ defaults to `objectid,obs_date,impact,impact_items,obs_depth,obs_depth_v2,historic,status`; `*` and fields outside that allowlist exit 2 before connecting. Its `--where` (for `query` and `count`) may reference only those fields, with literals, comparison operators, parentheses and `AND`/`OR`/`NOT`/`IN`/`IS`/`NULL`/`LIKE`/`BETWEEN`/`DATE`/`TIMESTAMP`; other identifiers, functions, subqueries, quoted identifiers, comments or unparseable filters exit 2 before connecting. Its `describe` output includes only allowlisted fields. Geometry uses WGS84; bbox filtering uses upstream intersects. Tables reject `--bbox`; use `--where` for attribute filtering. CSV requests no geometry, includes provenance columns and prefixes formula-like strings with an apostrophe. `--json --format csv` returns one CSV record in `results` with counts and truncation status.
- `layers --curated nz` combines both catalogues and lists their URLs in `meta.source_urls`, retaining the primary Auckland file in `meta.source_url`.
- Queries first select object IDs with the same filter, sort them and fetch at most 200 IDs per batch. ID selection is bounded by a 32 MiB response and the command’s aggregate byte/deadline limits, independently of the feature limit. `matched_count` reports the size of the returned ID selection; server-truncated ID selections also set `incomplete`. Missing returned IDs mark `incomplete` and `truncated`, with `missing_object_ids_count`. Without an OID, offset paging cross-checks the count and warns that ordering is unavailable.
- `describe`, `count` and `query` accept `--timeout SECONDS` (1–60, default 10). Enterprise MapServer layers need small bboxes; narrow the example bbox further or raise the timeout when needed. Commands have a 55-second deadline (within the common runner’s 60-second cap) and 64 MiB aggregate response bound; partial query/discovery results report truncation reasons.
- `services` and `search` traverse at most two folder levels, with `--max-requests` (default 40, maximum 50) and optional `--root INDEX`. Unvisited directories and failed folders/services are returned explicitly; failed discovery entries mark coverage truncated. Discovery includes FeatureServer, MapServer and ImageServer. `describe` also accepts service URLs for metadata, including tiles-only PC120 maps; `count` and `query` require numeric FeatureServer/MapServer layers. Service extents retain their declared source CRS and are metadata, not GeoJSON.
- `search TEXT --org ORG` searches all discovered service names plus layer names from at most `--max-services` services (default 20, maximum 50), prioritising service-name matches. It reports scanned services and `truncated` when coverage is incomplete. Raise the bound or choose another root to widen discovery.
- The client accepts only exact registry hosts and REST prefixes, including exact ArcGIS Online tenant IDs. Redirects, credentials, ports, arbitrary operations, query-string URLs and unsafe paths are refused before following them. Strip a copied `?f=json` from layer URLs.
- No tokens, login, edits, exports of imagery, overlay analysis or real-time flood predictions. AT roadwork status and dates can disagree: filter dates explicitly using the published field names.
- Dunedin/Hamilton road assets and Hamilton renewals are not closure feeds: catalogue roadworks/closure rows are HTML notices outside this skill. Flooded NZ is self-reported and has no stated reuse licence; the CLI restricts output fields, `--where` filters and field descriptions to its observation allowlist. Only that Council service is allowlisted within its contractor's ArcGIS tenant. Auckland DEM/DSM cannot be read with `identify`: the tiled image host's robots.txt disallows automated paths; requests to that host exit 7 before connecting (and multi-root `services`/`search` skip it and record it in `failed_directories`). Do not crawl its metadata, tiles or identify routes.

## References and checks

Read [references/source-notes.md](references/source-notes.md) for verification results, excluded routes, how to review a new layer, and bounds. [references/presets.json](references/presets.json) defines the presets. [references/orgs.json](references/orgs.json) is the runtime allowlist; [references/verification.json](references/verification.json) records live root checks, including failures. [references/curation-exclusions.json](references/curation-exclusions.json) records omitted catalogue feature layers.

Run `scripts/test_contract.py` for deterministic contracts and response assertions, and `scripts/smoke_test.py` for bounded live probes. Maintainers can rebuild the Auckland files using `python3 skills/nz-arcgis/scripts/curate_layers.py skills/nz-data-catalogue/data/catalogue.json.gz`; add `--reuse-verification` to retain bundled probe timestamps. Rebuild the additional selection with `python3 skills/nz-arcgis/scripts/curate_more_layers.py skills/nz-data-catalogue/data/catalogue.json.gz`; it verifies metadata/counts and records failures in [references/more-layer-exclusions.json](references/more-layer-exclusions.json).

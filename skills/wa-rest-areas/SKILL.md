---
name: wa-rest-areas
description: "Find Western Australian state road rest areas, stopping places, truck stops and roadhouses by highway, name or map box. Look up toilets, accessible facilities, shade, dump sites and 24-hour stay flags. No live availability or camping permission checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "transport"
  thecolab.source_owner: "Main Roads Western Australia"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://catalogue.data.wa.gov.au/dataset/mrwa-road-stopping-places"
  thecolab.allowed_domains: "gisservices.mainroads.wa.gov.au,catalogue.data.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "gated"
  thecolab.maintainer: "@adam91holt"
---

# WA state road rest areas

Use the Main Roads WA inventory for state roads. Some cloud servers receive
a rejection page. Run from a home connection if access is blocked (exit 4).

```bash
python3 skills/wa-rest-areas/scripts/cli.py find "Great Northern" --facility accessible-toilets --json
python3 skills/wa-rest-areas/scripts/cli.py find "Great Northern" --facility accessible-toilets --page 2 --json
python3 skills/wa-rest-areas/scripts/cli.py find Sandfire
python3 skills/wa-rest-areas/scripts/cli.py find --bbox 116,-21,117,-20 --format geojson
```

- The optional text matches part of a name, road number, road name, common
  road name, Main Roads region or local government area. Use distinctive
  words as the directory abbreviates names. Many stops are unnamed.
- `--facility` accepts `toilets`, `accessible-toilets`, `shade` (natural),
  `shelter` (constructed), `dump-site` (effluent) or `stay-24h`. Only a
  positive toilet count or an explicit Yes matches the relevant filter.
  Report `meta.unknown_facility_excluded` alongside the matches.
- Preserve the place type, especially heavy vehicle areas and private
  roadhouses. The 24-hour flag does not confirm camping rights or access.
  Counts are numbers of facilities. Null and Unknown mean unreported.
- `--bbox` filters locally by WGS84 point within west,south,east,north
  in degrees, including boundaries. GeoJSON uses longitude then latitude.
- Follow `meta.next_page` until null for all matches (25 per page).
  `latest_data` is the WA catalogue date, not a facility inspection date.
  Retrieval is UTC. The directory does not show real-time conditions.
- No matches or invalid page exits 2, network failure 5, and changed,
  empty or incomplete data 6. See [source notes](references/source-notes.md).

## Attribution

[Road Stopping Places](https://catalogue.data.wa.gov.au/dataset/mrwa-road-stopping-places),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI selects
fields, filters places and converts coordinates. The fixture is a trimmed extract.

The Commissioner of Main Roads is the creator and owner of the data and Licenced Material, which is accessed pursuant to a Creative Commons (Attribution) Licence, which has a disclaimer of warranties and limitation of liability.

`scripts/test_contract.py` checks fixtures offline. `scripts/smoke_test.py` adds a live read.

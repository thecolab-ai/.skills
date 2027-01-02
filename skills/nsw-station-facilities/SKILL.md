---
name: nsw-station-facilities
description: "Find accessibility statements and facilities for train stations, ferry wharves and interchanges across New South Wales, Australia by name, TSN or area. Includes listed lifts, toilets, parking and short platform flag. No live outages or access guarantees."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport for NSW"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://opendata.transport.nsw.gov.au/data/dataset/25f006fd-d0fb-4a8e-bfda-7ea4033c1aeb/resource/e9d94351-f22d-46ea-b64d-10e7e238368a/download/locationfacilitydata.csv"
  thecolab.allowed_domains: "opendata.transport.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW station, wharf and interchange facilities

Run from the skill folder with Python 3.10+ and the repository library.

```bash
python3 scripts/cli.py "Central Station"
python3 scripts/cli.py 225010 --format json
python3 scripts/cli.py "Abbotsford" --bbox 151,-34,152,-33 --format geojson
```

- Search for part of a name ignoring case, accents and apostrophes, an exact numeric Transport
  Stop Number (TSN), or a bounding box (west,south,east,north in degrees,
  WGS84, inclusive). Filters combine. Use `--json` for JSON as well.
  Some coach stops are outside NSW. Verify the name and address.
- Provide the file date, UTC retrieval time, source URL, location and
  TSN. Report the full accessibility wording alongside listed features.
  Assistance features may appear at sites labelled Not Accessible.
  A short platform flag does not specify affected services or cars.
- Quote morning and afternoon peak periods as listed. Blanks are unknown.
  The file does not establish staffing hours, fare rules or crowd levels.
- The file has no site inspection dates. Do not promise working lifts,
  toilet access, parking availability or a step-free trip. Missing facilities
  or a null list mean unknown. Counts cover published locations and matches
  only. Flag files over 90 days old as possibly stale.

Credit [Transport for NSW](https://opendata.transport.nsw.gov.au/data/dataset/public-transport-location-facilities-and-operators).
The [open data licence](https://opendata.transport.nsw.gov.au/datalicence)
is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI and
trimmed sample select and reformat the data. See [source notes](references/source-notes.md).

Unreadable short platform flags and absent accessibility or mode labels stay null. `meta.warnings` names affected locations and skipped rows, including duplicate TSNs.

Transport for NSW robots.txt excludes /search/ and /search? and permits the direct dataset requests used here.

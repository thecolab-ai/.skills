---
name: wa-abrolhos-moorings
description: "Check Western Australia’s Houtman Abrolhos Islands public mooring numbers, locations and published depths. Compares DPIRD tables with its map, including conflicting entries. No navigation, vessel suitability, reservations or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "transport"
  thecolab.source_owner: "Department of Primary Industries and Regional Development, Western Australia"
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
  thecolab.source_url: "https://catalogue.data.wa.gov.au/dataset/abrolhos-islands-public-moorings"
  thecolab.allowed_domains: "catalogue.data.wa.gov.au,public-services.slip.wa.gov.au,www.dpird.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WA Abrolhos public mooring records

Compare two DPIRD publications for the Houtman Abrolhos Islands. **Historical directory records only. Current depths, condition, availability and vessel suitability are unknown. Unsuitable for navigation or anchoring.**

```bash
python3 skills/wa-abrolhos-moorings/scripts/cli.py --number AI-50
python3 skills/wa-abrolhos-moorings/scripts/cli.py --location 'White Bank' --group Easter --json
python3 skills/wa-abrolhos-moorings/scripts/cli.py --bbox 113.6,-28.34,113.62,-28.3 --format geojson
```

- With no filters, return all paired records. Combine filters to narrow results. Number accepts an optional AI prefix and leading zeroes. Location matches part of either name. Group matches part of the map group. Both ignore case.
- Show both published depths in metres and any disagreement. Even identical values can be out of date. The separate vessel size field is from the map. Do not infer a limit or substitute it for depth. A name difference can be as small as a directional label.
- Counts refer to entries. Keep the introductory count separate. The CLI flags differences between it and the tables. If mooring numbers differ between publications the comparison fails. All matches come back together.
- The box is west,south,east,north in WGS84. It includes edges and filters map points locally. GeoJSON uses map longitude then latitude. Table coordinates are outside this comparison.
- `meta.latest_data` is the WA catalogue update date (AWST, UTC+8). `page_modified` is the page timestamp with offset. Neither dates a depth survey. A source date over a year old triggers a warning. Retrieval is UTC.
- Invalid input or no match exits 2, blocked access 4, network failure 5, malformed or incomplete sources 6.

## Attribution and use

Map © State of Western Australia, DPIRD. [Abrolhos Islands Public Moorings (DPIRD-085)](https://catalogue.data.wa.gov.au/dataset/abrolhos-islands-public-moorings) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI selects fields, requests WGS84, filters and pairs entries by number.

The separate [mooring tables](https://www.dpird.wa.gov.au/individuals/recreational-fishing/marine-protected-areas/houtman-abrolhos-islands/houtman-abrolhos-islands-mooring-locations/) are subject to [DPIRD website terms](https://www.dpird.wa.gov.au/terms-of-use/). Access is for department information and links. Commercial copying or reuse needs prior written permission subject to stated exceptions including fair dealing. See [source notes](references/source-notes.md).

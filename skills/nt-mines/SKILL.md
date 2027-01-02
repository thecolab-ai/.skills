---
name: nt-mines
description: "Find mine sites and feasibility projects in Australia's Northern Territory by name, primary commodity, reported status or map box. Returns approximate MODAT points, map sheets, mining methods, occurrence sizes and deposit models when recorded. Excludes tenements, production, approvals and real-time operation."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Northern Territory Geological Survey"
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
  thecolab.source_url: "https://geoscience.nt.gov.au/contents/prod/Downloads/Mineral_Deposits/MINESITES_kml.zip"
  thecolab.allowed_domains: "geoscience.nt.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory mines

Read the [Northern Territory Mines](https://data.nt.gov.au/dataset/strike---northern-territory-mines) export from this directory using Python 3.10+ and network access.

```bash
python3 scripts/cli.py --name Finniss
python3 scripts/cli.py --commodity Gold --status 'Operating mine' --json
python3 scripts/cli.py --bbox 136.4,-14,136.5,-13.9 --format geojson
python3 scripts/cli.py --page 3 --json
```

Search the mine subset of the Mineral Occurrences Database (MODAT). Combine a case-insensitive name fragment with exact primary commodity and status labels, ignoring case. Labels observed include Operating mine, Care and maintenance and Feasibility. Use Mt or Mount, with or without project parentheses. Rare earths and rare earth elements match REE. Case, accents, quotes and dash styles are ignored. Secondary commodities can be truncated and are excluded. Different projects can share a point. Preserve each MODAT ID.

Explicit parentheses keep the project qualifier specific. For example, `--name 'Finniss (Grants)'` excludes Finniss (Grants UG). Duplicate MODAT IDs are skipped even when one point has bad coordinates.

Report mineral field, occurrence size and deposit model as geological labels where supplied. Size is not a resource estimate.

Coordinates are approximate WGS84 longitude then latitude in decimal degrees. Bounding boxes use west,south,east,north inclusive and select points locally. A point does not describe the mine footprint. The default lists all records in source order, 25 per page. Follow next_page until null for all matches. Check the export date across pages and report returned, total and any skipped points by name. A layer without mine points is unverifiable and exits 6. A failed match with skipped points is unverifiable. Null means unknown.

Cite the source URL, export date and UTC retrieval time. The archive member date has no stated time zone and individual record dates are unknown. Treat status as the published map label only. Current operations, completeness beyond this subset and permissions are unknown.

Credit Northern Territory of Australia (Northern Territory Geological Survey) 2020, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [metadata](https://www.ntlis.nt.gov.au/metadata/export_data?type=html&metadata_id=FA9808BABD9D2375E040CD9B21442B6C) excludes logos and otherwise noted material. This skill selects fields, filters and reformats map points. See [source notes](references/source-notes.md).

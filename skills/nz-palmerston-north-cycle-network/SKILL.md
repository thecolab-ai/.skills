---
name: nz-palmerston-north-cycle-network
description: "List the cycle lanes, shared paths, quiet streets and trails on Palmerston North City Council's cycle network, and whether each section is existing or only proposed. Answers \"does Ruahine Street have a cycle lane\", \"which Palmerston North streets have proposed cycle lanes\", \"shared paths near the river in Palmy\", \"which cycle sections need upgrading\". Palmerston North only. Not for route planning, travel times, closures, path conditions today, bike counts or other cities."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "manawatu-whanganui"
  thecolab.place: "palmerston-north"
  thecolab.category: "transport"
  thecolab.source_owner: "Palmerston North City Council"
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
  thecolab.source_url: "https://services.arcgis.com/Fv0Tvc98QEDvQyjL/arcgis/rest/services/TRANSPORT_CYCLENETWORK/FeatureServer/0"
  thecolab.allowed_domains: "services.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Palmerston North Cycle Network

Mapped sections of the city's cycle network from the council's open data.

```bash
python3 scripts/cli.py --street "Ruahine St"
python3 scripts/cli.py --status proposed --limit 30
python3 scripts/cli.py --type "Separated cycle lane" --json
python3 scripts/cli.py --needs-upgrading
python3 scripts/cli.py --near -40.355,175.61 --radius-m 500
python3 scripts/cli.py --bbox 175.60,-40.37,175.63,-40.35 --format geojson
```

- `--street` finds whole words in the road or path name, whatever the case, macrons or
  `Street`/`St` form. It does not look in the `from` and `to` columns.
- `--type` uses the map class. An unknown one is an error that lists the published ones.
- Filters can be combined. Lists stop at `--limit` (default 50). If `meta.next_offset`
  is set, run again with `--offset`.

## Reading the answer

- **Always give `status`.** `Proposed` is a plan, not something that exists. The layer
  gives no building date.
- One street can have several sections with different facilities. Name the section with
  `from` and `to`, and do not describe the whole street by one of them.
- `facility` is the council's description and `map_class` its simpler map category. They
  sometimes disagree. Give `facility`, or `map_class` if it is null.
- `length_m` is the length of the mapped line in metres. Do not add lengths up to a
  network total: some comments say that a section must not be counted.
- `condition` is `Needs upgrading` or null. Null does not mean good condition.
- `council_comment` is an undated working note, such as "Consider sealing/widening".
  Quote it as that, not as current fact.
- An empty answer means that the layer holds no matching section. It does not prove that
  a street has nothing for cyclists.
- `meta.latest_data` is when the council's copy was refreshed, about daily. It is not
  the date that a section was checked.

Credit Palmerston North City Council and give the source link and time. For other
councils' road surfaces use `nz-local-road-surfaces`. Terms, fields and failure codes
are in [source notes](references/source-notes.md). `scripts/arcgis.py` does the fetching.

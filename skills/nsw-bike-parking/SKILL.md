---
name: nsw-bike-parking
description: "Find NSW, Australia bike lockers and shared sheds at train stations, metro, ferry and bus interchanges by name, suburb or area. Shows published locker and rack capacities. No live vacancies or booking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport for NSW"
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
  thecolab.source_url: "https://opendata.transport.nsw.gov.au/data/dataset/bike-parking"
  thecolab.allowed_domains: "opendata.transport.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW bike lockers and sheds

Read the Bike Parking Summary worksheet from this directory.

```bash
python3 scripts/cli.py --search Blacktown
python3 scripts/cli.py --interchange Ferry --type locker --json
python3 scripts/cli.py --search "St Mary's" --type shed --json
python3 scripts/cli.py --bbox 150.99,-33.82,151.01,-33.81 --format geojson
```

- Search for part of a suburb or location, or a full TSN, site ID or
  interchange type. Case, accents, quotes and dashes are ignored.
  Use `--interchange Ferry` to exclude street-name matches such as Peats
  Ferry Rd. Combine with a search, locker or shed type and a box.
  Keep separate rows for different entrances. Report any skipped rows.
  The source can include spelling errors or locations marked TBA.
- Report published quantities and the workbook period (`latest_data`).
  The file upload can be later. Retrieval is UTC. Rack, vertical and
  multi-tier spaces are components of the shed total. Keep locker counts
  separate. Zero means recorded zero. Blank and TBA values are unknown.
  Neither listed capacity nor a point confirms opening, access or vacancy.
- Apply an inclusive WGS84 box west,south,east,north in degrees locally.
  Points are approximate. GeoJSON uses longitude,latitude and null geometry
  for missing points. A box excludes those records. Results follow worksheet
  order. Report returned and matched counts. Limit defaults to 10 (1–500).
  Paging covers the workbook download before local truncation.

Credit [Transport for NSW](https://opendata.transport.nsw.gov.au/data/dataset/bike-parking)
under the [data licence](https://opendata.transport.nsw.gov.au/datalicence)
(CC BY 4.0). Output selects and reformats summary rows. No endorsement.
The [acceptable use policy](https://opendata.transport.nsw.gov.au/sites/default/files/2024-09/TfNSW-Acceptable-Use-Policy.pdf)
prohibits excessive or disruptive use. See [source notes](references/source-notes.md).

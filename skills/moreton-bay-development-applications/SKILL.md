---
name: moreton-bay-development-applications
description: "Find mapped development applications by DA number or map box in Moreton Bay, Queensland, Australia. Filter by decision code and retrieve the council's descriptions, status, dates, decisions, statistical area codes and tracker links. No parcel boundary or permission assessment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "moreton-bay"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "City of Moreton Bay"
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
  thecolab.source_url: "https://services-ap1.arcgis.com/152ojN3Ts9H3cdtl/ArcGIS/rest/services/MyStreet/FeatureServer/0"
  thecolab.allowed_domains: "services-ap1.arcgis.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Moreton Bay development applications

Use `--application` for one complete DA reference, including any change
suffix. It searches the whole map unless you also supply a box.
For an area, use `--bbox` with WGS84 west longitude,
south latitude, east longitude and north latitude in decimal degrees.
The council server selects mapped points intersecting the box, including
its edges. A point cannot establish parcel boundaries or affected neighbours.

```bash
python3 skills/moreton-bay-development-applications/scripts/cli.py --application DA/37251/2018/V4CHG/2 --json
python3 skills/moreton-bay-development-applications/scripts/cli.py --bbox 152.95,-27.09,152.96,-27.08 --decision refused --limit 2
python3 skills/moreton-bay-development-applications/scripts/cli.py --bbox 153.09,-27.25,153.12,-27.21 --limit 2 --json
python3 skills/moreton-bay-development-applications/scripts/cli.py --bbox 153.09,-27.25,153.12,-27.21 --offset 2 --limit 2
python3 skills/moreton-bay-development-applications/scripts/cli.py --bbox 153.101,-27.232,153.103,-27.23 --format geojson
```

- Use `--decision` for an exact council code such as `APPROVED` or `REFUSED`.
  The server applies all filters together before counting and paging.
  Reference separators can be slashes, spaces or dashes. For example,
  `“DA 2026–7”` matches `DA/2026/0007`.
- Report the application number, description, status and any decision
  separately. A Current application can have a decision. Quote unfamiliar
  codes as published. Keep the DA Tracker link with its record. Null means unknown.
  Dates use Queensland time (AEST, UTC+10 year round).
- Give the source URL, layer edit time (`latest_data`) and retrieval time,
  both UTC. The City of Moreton Bay describes weekly coverage of applications
  deemed properly made since 1 February 2016. Recent changes may be missing.
  An empty list means no mapped records matched the supplied filters.
  Never infer that a particular property has no applications.
- Results are ordered by lodgement time descending. Report `total` mapped
  rows and `returned` on this page. Start at offset zero, then use
  `--offset` with `next_offset` until `paging_complete` is true. Keep
  `--limit` (1–100, default 25) and the filters unchanged. Restart on a changed
  layer timestamp or count. The same application may have multiple points.
  Disclose `skipped` and `skipped_records` when a page has unusable rows.
  The next offset includes these rows.
- `--json` returns records with longitude, latitude pairs. `--format geojson`
  returns a Point FeatureCollection with the same metadata.

[Development Applications](https://www.arcgis.com/home/item.html?id=69f11a6be20b4671a6468de83b45b20d)
from City of Moreton Bay (MBRC 2022), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the council and identify changes. Results select attributes,
reproject coordinates and format times. The source host refused access
to robots.txt during verification.

See [source notes](references/source-notes.md) for checks. The CLI uses
`scripts/provenance.py` for envelopes and spatial inputs. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live probe.

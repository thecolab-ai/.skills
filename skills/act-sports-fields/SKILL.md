---
name: act-sports-fields
description: "Locate Canberra sports fields, cricket pitches, practice nets and courts in the ACT, Australia by suburb, ground, sport, field number or map box. Returns dimensions, ownership and maintenance records. Excludes booking, closures and live availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.place: "canberra"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "ACT Government"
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
  thecolab.source_url: "https://www.data.act.gov.au/d/rp3c-4qcq"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT sports fields

Read [ACT Government sports field assets](https://www.data.act.gov.au/d/rp3c-4qcq) in Canberra.

```bash
python3 skills/act-sports-fields/scripts/cli.py --suburb Weetangera --field 101
python3 skills/act-sports-fields/scripts/cli.py --ground "O'Connor" --sport nets --json
python3 skills/act-sports-fields/scripts/cli.py --sport AFL --json
python3 skills/act-sports-fields/scripts/cli.py --bbox 149.04,-35.26,149.06,-35.24 --format geojson
```

- Combine filters or omit them for the full inventory. Suburb and field number match exactly. Ground matches part of the location. Names ignore case, accents, quotes and dash styles.
- If no assets match all filters, “playing fields” also tries “playing field”. Use the singular form to find both spellings at grounds such as Deakin.
- Sport matches part of the published subtype, so `football` can include touch football. `AFL` searches Australian Rules, including shared cricket fields. `cricket pitches` searches Cricket Pitch.
- The portal intersects field polygons with the WGS84 box (west, south, east, north in degrees). GeoJSON includes complete field boundaries. JSON without geometry is smaller.
- Keep the asset ID and location with the field number. Numbers can repeat or be absent. Preserve unknowns as null. Length and width are metres and area is square metres. Fields can overlap.
- Quote `ownership`, `maintained_by` and `leased` as recorded, including the source spelling `UNLEASDED`. These labels do not establish public access. Report `meta.skipped` and `meta.skipped_ids` if present.
- Cite source URL, individual edit date if known, portal update and retrieval time (UTC). These records may omit other owners and cannot establish availability, permitted access, closures or bookings. See [source notes](references/source-notes.md).

Credit © Australian Capital Territory for these filtered and reformatted data. [ACT copyright](https://www.act.gov.au/copyright) generally permits reuse of its website content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), subject to exceptions including third-party content. The dataset lists no separate licence.

The ACT data portal’s robots.txt asks for one second between requests.

A verified empty listing exits 0. No fields listed. Access and closures are unknown.

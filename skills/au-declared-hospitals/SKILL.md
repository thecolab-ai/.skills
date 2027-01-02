---
name: au-declared-hospitals
description: "Look up Australian declared hospital map listings by name, suburb, postcode or state. Shows public, private same-day and private overnight hospital types and street addresses as published. Cannot confirm current declarations, insurance agreements, cover or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Australian Government Department of Health, Disability and Ageing"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://services5.arcgis.com/OvOcYIrJnM97ABBA/arcgis/rest/services/Declared_Public_Hospitals/FeatureServer/0"
  thecolab.allowed_domains: "services5.arcgis.com,www.arcgis.com,www.health.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian declared hospital maps

Find facilities on the Department's maps of hospitals declared for health
insurance business. Run from this skill directory.

```bash
python3 scripts/cli.py public --find "Northern Beaches Hospital"
python3 scripts/cli.py private --postcode 0810 --json
```

Choose `public` or `private`. Omit filters for the national layer. Combine
`--state` (abbreviation), `--postcode` (four digits) and `--find` (part of a
hospital or suburb name, ignoring case, accents, apostrophes and differences
in spacing, dashes, full stops or parentheses). A search consisting only of
full stops or parentheses matches those characters literally. Filters run locally.

Report each map's month, hospital type and address as published. Private
listings distinguish same day from overnight. A hospital can appear on both
maps. Search both separately if needed and retain both labels and dates.
Even a street address may differ between layers or be outdated.
The maps can lag the [current register](https://www.health.gov.au/resources/publications/list-of-declared-hospitals).
They cannot establish current [declarations](https://www.health.gov.au/topics/hospital-care/our-role/hospital-declarations),
operating status, insurer agreements, benefits or services.

JSON `meta` contains the layer URL, UTC retrieval, map month, national count,
matches, paging and skipped records. Report partial and stale warnings.
Exit 2 means invalid input or no match, 4 blocked, 5 unavailable and 6
unverifiable data. An absent listing leaves current declaration unknown.

Adapted from the Australian Government Department of Health, Disability and
Ageing [public hospital map](https://www.arcgis.com/home/item.html?id=993306f6a3f948b4a8224f54b0e1944a)
(based on Australian Institute of Health and Welfare material) and
[private hospital map](https://www.arcgis.com/home/item.html?id=07a4bd1c78a94411adb7ede33f02053e)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribute the
sources and indicate changes. See `references/source-notes.md`. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

Health excludes search and administrative pages in robots.txt. The ArcGIS layer host returned HTTP 403 for robots.txt, so its crawler rules could not be verified.

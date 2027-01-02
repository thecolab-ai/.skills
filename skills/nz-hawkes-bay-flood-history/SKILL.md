---
name: nz-hawkes-bay-flood-history
description: "Check whether a Hawke's Bay location is inside the area the five local councils mapped as flooded in Cyclone Gabrielle (February 2023, the NIWE event), and how it was observed. Use for \"was this address, orchard or suburb flooded in Gabrielle?\" in Napier, Hastings, Wairoa, Esk Valley or Central Hawke's Bay, given a latitude and longitude. Does not cover flood depth, whether a building flooded, future flood risk, land categories, insurance, or flooding outside Hawke's Bay."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "Hawke's Bay Regional Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://services1.arcgis.com/hWByVnSkh6ElzHkf/arcgis/rest/services/Flood_Extent_Observations_gdb/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hawke's Bay flood history

`scripts/cli.py` looks a point up in the
[observed flood extents](https://www.arcgis.com/home/item.html?id=674a0badb22848c7a1af09159d8bcd26)
that Hawke's Bay's five councils map together from photos, video, satellite images, building
inspections and ground contours.

```bash
python3 scripts/cli.py at --lat -39.498627 --lon 176.846971
python3 scripts/cli.py at --lat -39.64 --lon 176.84 --within 500 --json
python3 scripts/cli.py events
```

- `at` answers for one WGS84 point. Turn an address into coordinates first, because the skill does
  not look addresses up. `--within` (1 to 2000 metres) also reports mapped flooding near the point.
- Each result is one event, with `relation` saying whether the point is `inside` or only `nearby`,
  the map `version`, and the `observation_method` in the councils' words.
- `events` lists the events in the map today. Only the councils' current version is read. Older
  drafts in the same layer are left out.

## Answering

- An empty result means the councils recorded no flooding at that point. **It is not proof the place
  stayed dry.** Say so.
- The extents have no depth. A building inside one "does not necessarily indicate that building was
  flooded", in the councils' words.
- The map is about the past. It is not a hazard rating, a risk category or advice for a purchase.
  The councils say it cannot replace a site investigation.
- Give the event, the version, `latest_data` (when the map last changed) and the source link.
- A point outside Hawke's Bay is an error, because the councils did not map it.

Data is CC BY 4.0. Credit all five councils, as in `meta.licence`. Read
[source notes](references/source-notes.md) before changing the query. Tests:
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).

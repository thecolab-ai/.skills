---
name: nz-doc-drone-zones
description: "Look up the drone zone (green, orange or red) that the Department of Conservation publishes for public conservation land, separately for recreational, commercial and research flying, by latitude and longitude, place name or conservation unit number. Use for \"what DOC drone zone is Aoraki/Mount Cook, Tongariro or Cathedral Cove?\" Does not cover airspace, aerodromes or Civil Aviation rules, council parks, private land, temporary closures, or whether a flight or permit is approved."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "outdoors"
  thecolab.source_owner: "Department of Conservation"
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
  thecolab.source_url: "https://services1.arcgis.com/3JjYDyG3oajxU6HO/arcgis/rest/services/Drone_Zones/FeatureServer"
  thecolab.allowed_domains: "services1.arcgis.com,www.doc.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# DOC drone zones

`scripts/cli.py` reads the Department of Conservation's (DOC)
[Drone Zones](https://www.arcgis.com/home/item.html?id=932aa5d8e2424475ad3927fc1dcf5bbc) map of about
11,000 areas of public conservation land.

```bash
python3 scripts/cli.py at --lat -43.595 --lon 170.141
python3 scripts/cli.py at --lat -36.83 --lon 175.79 --within 1000 --use recreational --json
python3 scripts/cli.py place "Cathedral Cove"
python3 scripts/cli.py unit H36001
```

- `at` gives the zones at one WGS84 point. `--within` (1 to 5000 metres) adds areas close by, marked
  `nearby`.
- `place` searches DOC's area names. Every word must match, macrons and case do not matter. A search
  that is too broad is refused with the number of matches.
- `unit` looks up a conservation unit number exactly.
- `--use` limits the answer to `recreational`, `commercial` or `research`. Without it all three are
  given, because the same place often has different zones for each.

## Answering

- Give the zone for the use the person has in mind. `meta.zone_meaning` holds DOC's description:
  green "drone use suitable", orange "drone use may be suitable", red "drone use not suitable unless
  there are exceptional circumstances".
- **A zone is not permission.** DOC says "All aircraft operating on conservation land need a permit",
  green zones included. Link the [permit page](https://www.doc.govt.nz/drones/).
- An empty result means the point is on no land in this map. It gives no classification. Other
  owners' rules and Civil Aviation rules still apply and are not covered here.
- A `null` zone means that use was not answered. Check `meta.partial` and the warnings.
- State the data date and the retrieval time. DOC asks users to say the data may now be out of date.

Credit "Crown copyright: Department of Conservation Te Papa Atawhai" under CC BY 4.0. Read
[source notes](references/source-notes.md) before changing the query. Tests:
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).

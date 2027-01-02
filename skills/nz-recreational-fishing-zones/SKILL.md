---
name: nz-recreational-fishing-zones
description: "Check whether a fishing or diving spot is inside a Hauraki Gulf high protection area or seafloor protection area (the 2025 Act) or the Motiti Protection Area reefs off Tauranga (Astrolabe, Schooner Rocks, Plate Island). Use for \"is this spot in a no-fishing zone, near The Noises, Kawau, Tiritiri, Little Barrier, the Aldermens or Astrolabe Reef?\" by latitude and longitude, and to list the areas and Motiti corner coordinates. Does not cover marine reserves (use nz-marine-reserves), bag or size limits, rāhui, shellfish or fisheries closures, cable zones, or other regions, and never says fishing is allowed."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "recreation"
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
  thecolab.source_url: "https://services1.arcgis.com/3JjYDyG3oajxU6HO/arcgis/rest/services/DOC_HaurakiGulf_TikapaMoana_MarineProtectionAct_HFV/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com,www.doc.govt.nz,www.boprc.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Marine protection areas: Hauraki Gulf and Motiti

`scripts/cli.py` reads two official maps:

- the Department of Conservation's (DOC) 12 high protection areas and 5 seafloor protection areas under the
  Hauraki Gulf / Tīkapa Moana Marine Protection Act 2025
- Bay of Plenty Regional Council's 3 Motiti protection areas in its operative coastal plan

```bash
python3 scripts/cli.py at --lat -36.69 --lon 174.98
python3 scripts/cli.py at --lat -37.54 --lon 176.43 --within 1000 --json
python3 scripts/cli.py areas --kind high
python3 scripts/cli.py areas --name "tiritiri"
python3 scripts/cli.py points --area MPA1
```

- `at` checks one WGS84 point. `--within` (1 to 20000 metres) also lists areas whose edge is that
  close. `relation` is `inside` or `nearby`.
- `areas` lists all 20. `--kind` takes `high`, `seafloor` or `motiti`. `--name` matches every word.
- `points` gives the council's published corner coordinates for `MPA1`, `MPA2` or `MPA3`, in order.

## Answering

- Name the kind of area. **The kinds have different rules**, so open the result's `rules_url` and
  answer from that page. Commercial, customary and permit exceptions are there too.
- **An empty result is never permission to fish.** It means the point is in none of these 20 areas.
  Marine reserves, rāhui, closures and catch limits are separate checks.
- If `meta.partial` is true, one map did not answer. Read `meta.sources` and say which was not checked.
- Near an edge, use `--within` and give the distance searched. The maps do not settle a legal
  boundary. DOC and the council publish the coordinates that do.
- Give the map's data date and retrieval time. DOC asks users to say the data may now be out of date.

DOC data is CC BY 4.0, Crown copyright. Motiti data is CC BY-ND 4.0: share the values unaltered.
The council's [web pages](https://www.boprc.govt.nz/website-terms-of-use/) are for personal,
non-commercial use, so link the rules rather than copying them. Read
[source notes](references/source-notes.md) before changing a query. Tests:
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).

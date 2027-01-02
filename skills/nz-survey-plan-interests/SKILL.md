---
name: nz-survey-plan-interests
description: "Look up a New Zealand survey plan (DP, DPS, SO, LT or ML number) and list the easements, covenants, leases, esplanade strips, licences and other non-primary parcels drawn on it, with areas and land district. Use for 'what easements are on DP 414898' or 'any covenant areas on this plan'. Needs a plan number, not an address or title. Not the easement wording, who benefits, owners, lot boundaries or legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Herenga ā Nuku Aotearoa, the Outdoor Access Commission"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://maps.herengaanuku.govt.nz/maps/rest/services/Property/MapServer"
  thecolab.allowed_domains: "maps.herengaanuku.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand survey plan interests

Run from this skill directory. Add `--json` for machine-readable output.

```bash
python3 scripts/cli.py plan "DP 414898"
python3 scripts/cli.py plan "DP 577035" --type easement --limit 10 --json
python3 scripts/cli.py plan "DP 25866" --district Otago
```

1. Ask for the plan number if the user gives only an address or a title. It is in the legal
   description on the title, such as "Lot 2 DP 414898".
2. Give the kind and the number: DP, DPS (old South Auckland plans), SO, LT (lodged, not yet
   deposited) or ML (Māori Land). A DP answer includes its lettered parts, such as `DP 577035/B`.
3. An answer takes about 10 seconds, because the service searches 900,000 parcels.

## Reading the answer

- One plan often covers many lots. A record means that the easement or covenant is drawn on this
  plan, **not** that it burdens or benefits the user's lot. Say so, and point to the title and the
  instrument. There is no instrument number, wording or owner here.
- `appellation` is the label on the plan, such as "Area B DP 25866". `plans` lists every plan that
  shows the parcel. `plan_match` says when only the description names the plan.
- `calculated_area_m2` is measured from the map and `survey_area_m2` is from the survey. Either can be
  null. `shape: line` is an easement drawn as a centreline: it has a mapped length and no area.
- `type` is the source's wording. `DCDB` is an old digitised record with no purpose given.
- Old DP numbers were reused in each land district. If the notice says so, use `--district`.
- An empty, complete result confirming lots in the requested district means that the plan is known and has none of these parcels
  drawn on it. Land covenants and other interests are often registered with no area on a plan, so
  never say that the land is free of them.
- `partial` is true when `--limit` cut the list, `skipped` names unreadable records, or
  `more_not_read` is true.
- The copy is monthly and gives no refresh date. `newest_title_in_service` is the newest title in the
  same service, which shows roughly how old it is. Give that and the retrieval time and warn that the copy may be out of date.
- Exit 2 is a bad or unknown plan, type or district, 4 blocked, 5 network failure, 6 changed format.

Data is CC BY 4.0. Credit the Outdoor Access Commission and Toitū Te Whenua Land Information New
Zealand. See [source notes](references/source-notes.md).

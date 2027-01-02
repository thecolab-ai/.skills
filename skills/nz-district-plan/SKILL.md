---
name: nz-district-plan
description: "Look up the council district plan zone and mapped overlays (precincts, heritage, noise, hazard areas, designations) at a point in Auckland, Wellington city, Canterbury, New Plymouth, Palmerston North, Taupō, Rotorua and Waipā. Use for 'what is this site zoned', 'is this address residential or rural' or 'which overlays apply here'. Returns the council's zone name, whether the plan is operative or proposed, and a link. Needs coordinates, says 'not covered' elsewhere, and never says what may be built."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland,wellington,canterbury,taranaki,manawatu-whanganui,waikato,bay-of-plenty"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "New Zealand councils"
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
  thecolab.source_url: "https://unitaryplanmaps.aucklandcouncil.govt.nz/upviewer/"
  thecolab.allowed_domains: "dp.hurunui.govt.nz, districtplan.ccc.govt.nz, districtplan.npdc.govt.nz, eplan.selwyn.govt.nz, eplan.taupodc.govt.nz, eplan.wellington.govt.nz, gis.wcc.govt.nz, services.arcgis.com, services1.arcgis.com, services2.arcgis.com, services6.arcgis.com, services7.arcgis.com, services9.arcgis.com, unitaryplanmaps.aucklandcouncil.govt.nz, waimakariri.isoplan.co.nz, www.ashburtondc.govt.nz, www.kaikoura.govt.nz, www.mackenzie.govt.nz, www.pncc.govt.nz, www.rotorualakescouncil.nz, www.timaru.govt.nz, www.waimatedc.govt.nz, www.waipadc.govt.nz, www.waitaki.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ District Plan

Finds the right council for a point, asks that council's public map layer, and returns its zone name, plan status and link.

## Commands

```bash
# Zone at a point
python3 skills/nz-district-plan/scripts/cli.py zone --lat -36.8530 --lon 174.7475 --json
# Overlays, precincts and designations at a point
python3 skills/nz-district-plan/scripts/cli.py overlays --lat -36.8530 --lon 174.7475 --json
# Covered councils, plan status and terms (no network)
python3 skills/nz-district-plan/scripts/cli.py councils --json
```

The commands take WGS84 coordinates only. For an address, find its coordinates with an address lookup skill first, and use a point inside the property, not on the road.

## Coverage

| Area | Zone | Overlays | Status comes from |
|---|---|---|---|
| Auckland | yes | 21 layers | each zone record |
| Wellington city | yes | 68 layers | each zone record |
| Canterbury (10 councils) | yes | no | the layer's title |
| New Plymouth | yes | 33 layers | the plan's title: part operative |
| Palmerston North | yes | 10 layers | not stated |
| Taupō | yes | 20 layers | each zone record |
| Rotorua | yes | no | the council's item page |
| Waipā | yes | 14 layers | the council's item page |

Every other council returns `not_covered`.

## Reading the answers

- **Never say what someone may build.** A zone name is a label. The plan's rules and the council decide what is allowed.
- Give the zone, its `status`, the plan name and the `link` together, plus `meta.latest_data` when present.
- **Selwyn, Timaru and Waimakariri** have newer partially operative plans. The layer still holds the earlier plan's zones, so the status is `earlier operative plan, partly replaced`. Send people to the linked newer plan.
- Repeat `meta.warnings`. They cover proposed plan changes, old data and points on a road.
- `result` has different kinds of "nothing", and none of them means unrestricted land:
  - `not_covered`: this skill has no layer for that council.
  - `no_zone_at_point`: the council is covered, but its layer has a gap there, often a road or water.
  - `overlays_not_available`: overlays are unknown for that council.
  - `none_of_the_checked_overlays`: nothing in the layers under `checked`.
- `overlays` checks areas only, not features mapped as points or lines, such as many notable trees. If `complete` is false, name the overlays under `failed` as unknown.
- New Plymouth's Outstanding Natural Feature and Landscape layer refused location queries on 22 December 2026, so expect a partial answer there.

`overlays` makes one request per layer in Auckland, Taupō, Palmerston North and Waipā, and takes 6 to 18 seconds.

With `--json`, errors are JSON on stdout. Exit codes: 2 invalid input, 4 blocked, 5 source unavailable, 6 source format changed.

## Terms

- CC BY 4.0, crediting the council: Auckland, Canterbury Maps, New Plymouth, Palmerston North, Taupō, Rotorua and Waipā. Council boundaries are Stats NZ, CC BY 4.0.
- Auckland's page also says not to republish a substantial amount without written consent.
- Taupō asks for a set statement on derived work. It is in `plan.terms`.
- **Wellington states no open licence.** Its page says the layer was made for the district plan and asks people to contact the council about other uses. Check before republishing or using it commercially.

## Resources

- `scripts/cli.py` - commands; `scripts/plans.py` - councils, layers and permitted fields; `scripts/provenance.py` - result envelope
- `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` - layer list, plan status evidence and traps

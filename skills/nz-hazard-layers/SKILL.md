---
name: nz-hazard-layers
description: "Show what published New Zealand hazard maps say at a point (latitude and longitude): flood, tsunami evacuation zone, liquefaction, active fault and landslide. Use for \"what hazards affect this house\", \"is this in a flood zone\", \"is it in a tsunami evacuation zone\", \"is there a fault nearby\" or \"has anyone mapped liquefaction here\". Each map gets its own answer (mapped here, not mapped here, or no map found) with its source, date and licence. Gives no overall risk rating and does not replace a LIM report. Not for live warnings or recent earthquakes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "NEMA, GNS Science and New Zealand councils"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://services5.arcgis.com/cJn6oR1QqErYBL5d/arcgis/rest/services/Aotearoa_Tsunami_Evac_Zones/FeatureServer/117"
  thecolab.allowed_domains: "services5.arcgis.com, services.arcgis.com, services1.arcgis.com, services2.arcgis.com, services6.arcgis.com, services7.arcgis.com, gis.gns.cri.nz, mapping.gw.govt.nz, gis.ccc.govt.nz, gis1.ecan.govt.nz, maps.es.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ hazard layers

## Commands

```bash
python3 skills/nz-hazard-layers/scripts/cli.py at --lat -41.227 --lon 174.873
python3 skills/nz-hazard-layers/scripts/cli.py at --lat -43.506 --lon 172.727 --hazard flood --json
python3 skills/nz-hazard-layers/scripts/cli.py layers --region Otago --json
```

- `at --lat N --lon N [--hazard flood|tsunami|liquefaction|fault|landslide]` — checks
  every map this skill knows for that point. It makes up to 20 requests, one at a
  time, and usually takes 10 to 25 seconds.
- `layers [--region NAME] [--hazard NAME]` — the maps it knows, with publisher,
  licence and link.

Both take `--json`. The skill needs coordinates; it does not look up addresses.

## The three answers

| Result | Meaning |
| --- | --- |
| `mapped here` | The map has an entry at this point. Read it: the entry can be "Very Low" or "Negligible". |
| `not mapped here` | That map covers this point and shows nothing there. |
| `no map found` | Either this skill has no such map here, or the map is blank here and its publisher does not say which areas it covers. |

`reason` says which case applies.

## Answering

- **Never turn these into "no hazard", "safe" or an overall rating.** A blank map is
  often an area nobody has studied.
- Give each map's own words, its date and its publisher. Some maps are old: the
  Wellington slope map is from 1995.
- If `meta.partial` is true, some maps could not be reached. Name them from
  `could_not_check` and do not fill the gap. If one has `retry_after`, wait that long.
- If `meta.council_lookup_failed` is there, the national maps were still read but
  the council maps were not. Do not say the council has no map.
- An entry marked `superseded` has a newer map that this skill does not have.
- Fault traces are listed when they are within 1 km, on a map too coarse for one
  property.
- For a property decision, send the user to the council for a LIM report. For a
  tsunami warning, send them to https://www.civildefence.govt.nz/.

## Coverage

Tsunami and fault maps are national. Council maps held here:

| Region | Flood | Liquefaction | Landslide |
| --- | --- | --- | --- |
| Auckland | yes | yes | yes |
| Wellington | some rivers | yes | yes, earthquake only |
| Waikato, Otago, Southland, Manawatū-Whanganui | yes | yes | - |
| Canterbury | Christchurch only | yes, by district | - |
| Northland, Gisborne | yes | - | - |
| Hawke's Bay | Esk Valley only | - | - |
| Bay of Plenty | - | yes | - |

Taranaki, Tasman, Nelson, Marlborough and West Coast have national maps only. A dash
means this skill does not hold one, not that none exists.

## Licences

They differ by map, and `licence` on each result gives the terms as the publisher
states them. Check these before commercial use:

- **GNS fault data is non-commercial** (https://data.gns.cri.nz/af/). Northland's
  flood layer and the Wellington part of the tsunami map are also non-commercial.
- Waikato and Bay of Plenty layers do not allow derivatives.
- Several council services state no licence at all.

## Resources

- `scripts/cli.py`, `scripts/layers.py` (the list of maps), `scripts/test_contract.py`,
  `scripts/smoke_test.py`
- `references/source-notes.md` — how coverage is decided, and traps in each map

For earthquakes use `geonet-nz`; for fault geometry and shaking use `gns-hazards-nz`;
for other council map layers use `nz-arcgis`.

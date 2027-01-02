---
name: nz-horizons-observed-flooding
description: "Check which past floods Horizons Regional Council mapped at a location in the Manawatū-Whanganui region, from 1976 to 2026, with the event date and how each outline was made. Use for \"has this place in Feilding, Whanganui, Palmerston North, Taumarunui or Rangitīkei flooded before?\", old flood footprints, or the 2004, 2015 and 2026 floods, given a latitude and longitude. Does not cover flood depth, modelled 200-year or future flood risk (use nz-hazard-layers), whether a building flooded, live river levels, warnings, or places outside the Horizons region."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "Horizons Regional Council"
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
  thecolab.source_url: "https://services1.arcgis.com/VuN78wcRdq1Oj69W/ArcGIS/rest/services/NaturalHazards_ObservedFloodingExtent/FeatureServer"
  thecolab.allowed_domains: "services1.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Horizons past flooding

`scripts/cli.py` looks a point up in the
[observed flooding extents](https://www.arcgis.com/home/item.html?id=e98fcfef8c0843d8ac567bc6b39ea8ff)
that Horizons Regional Council supplies to district councils for LIM reports.

```bash
python3 scripts/cli.py at --lat -40.2246 --lon 175.56791
python3 scripts/cli.py at --lat -39.93 --lon 175.06 --within 500 --json
python3 scripts/cli.py layers
```

- `at` answers for one WGS84 point. Turn an address into coordinates first, because the skill does
  not look addresses up. `--within` (1 to 2000 metres) adds mapped flooding and stopbank breaches near
  the point.
- `layers` lists every map layer with its event date and number of shapes. It also names a layer that
  shows only where the photographs stop.

## Answering

- Say how each outline is known. `kind` is `observed`, `indicative` or `breach`. `evidence` holds the
  council's own notes on the shape. An `observed` layer can still hold shapes marked "Not Verified",
  "Indicative - from Satellite photo", "proxy - 200y wet extent" or "In Channel". Repeat those words.
- `indicative` shapes are old 1:50,000 mapping with no flood date. `source_created` is the date the
  record was made, not a flood.
- `event_date` comes from the layer name or the event label, and may be only a year or a month.
- An empty result means Horizons mapped no flooding there. **It is not proof the place stayed dry.**
- No depth, duration or building damage is published. The outlines are not a risk rating or advice
  about a purchase. For a property decision, point to the council or a LIM.
- If `meta.partial` is true, name the layers that were not read.
- The breach layer is dated 16 February 2024 by its name, but the points lie along the area flooded
  on 16 February 2004. Pass on the warning. Do not pick a year.

Data is CC BY 4.0, credit Horizons Regional Council. The council says use is "entirely at the risk of
the recipient" and reviews the map every two years, next in October 2027. Read
[source notes](references/source-notes.md) before changing the parser. Tests:
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).

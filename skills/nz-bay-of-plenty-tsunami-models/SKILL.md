---
name: nz-bay-of-plenty-tsunami-models
description: "Check whether a point in the Bay of Plenty, New Zealand falls inside each of three modelled tsunami flooding extents published by the regional council from GNS Science work: a 2 m wave, a 5 m wave and a 2,500-year event. Use for \"is my house in Papamoa inside the 5 m tsunami model?\" or \"which tsunami scenarios reach this part of Whakatāne?\". Does not give water depth, tsunami warnings, evacuation zones or routes (use nz-hazard-layers or Civil Defence for zones), past tsunamis, or anywhere outside the Bay of Plenty."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "Bay of Plenty Regional Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "high"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/NaturalHazard_TsunamiInundation_MaxDepth_2500ARI_2025/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bay of Plenty tsunami models

`scripts/cli.py` checks one point against three separate maps from Bay of Plenty Regional Council, drawn
from GNS Science modelling supplied in 2024.

```bash
python3 scripts/cli.py at --lat -37.631 --lon 176.183
python3 scripts/cli.py at --lat -37.637 --lon 176.183 --within 100 --json
```

- `at` always gives three results: `2 m wave`, `5 m wave` and `2,500-year`. `inside` is true, false, or
  null when that map could not be read or does not reach the point.
- `--within` (1 to 5000 metres) also says whether the mapped area comes that close, in `mapped_nearby`.
  Use it for a property, because one point is not a whole section.
- `zone_label` is the council's own colour word for the map.

## Answering

- **In an emergency, do not use this.** After a long or strong earthquake near the coast, people should go
  to high ground or inland at once. Current warnings and evacuation zones come from Civil Defence.
- `zone_label` colours name the three maps. They are not the red, orange and yellow evacuation zones and
  do not rank risk or depth, though they look alike. Say so if you quote them.
- The names say "Max Depth", but the maps publish no depth. Do not estimate one.
- `inside: false` means only that this model did not flood that point. It does not mean safe. The source
  does not mark the edge of the area that was modelled.
- `checked` is false if the point is beyond the map bounds and only the layer metadata was read, or if the query failed.
- Keep the scenarios separate. Do not combine them into one hazard rating.
- `latest_data` is when the map file last changed, not when the modelling was done.
- The maps also cover harbours and a strip of sea, so check the point is on the land you mean.

Credit "Bay of Plenty Regional Council, CC BY-ND 4.0" and the study in `meta.study`. The
[licence](https://creativecommons.org/licenses/by-nd/4.0/) allows sharing only unadapted, so report what
the maps say and do not publish altered ones. GNS Science accepts no responsibility for use by anyone
other than Emergency Management Bay of Plenty. Read [source notes](references/source-notes.md) before
changing the parser. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).

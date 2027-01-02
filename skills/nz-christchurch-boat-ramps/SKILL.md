---
name: nz-christchurch-boat-ramps
description: "Find boat ramps, slipways and dinghy ramps around Christchurch, Lyttelton Harbour, Akaroa and Banks Peninsula, New Zealand: where each ramp is, what it is made of, recorded length and width, and whether the council or a club owns it. Use for 'where can I launch a boat near Akaroa', 'boat ramps in Lyttelton' or 'is there a slipway at Purau'. From the council asset register. No tides, launch fees, trailer parking, depth, closures or access rules. For harbour warnings use canterbury-boating-notices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Christchurch City Council"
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
  thecolab.source_url: "https://gis.ccc.govt.nz/server/rest/services/OpenData/Structure/FeatureServer/0"
  thecolab.allowed_domains: "gis.ccc.govt.nz,www.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch boat ramps

Boat ramps and slipways in Christchurch City Council's asset register, from the Styx
River to Lyttelton Harbour, Akaroa and the Banks Peninsula bays. Run from the
repository root.

```bash
python3 skills/nz-christchurch-boat-ramps/scripts/cli.py --lat -43.8040 --lon 172.9670 --json
python3 skills/nz-christchurch-boat-ramps/scripts/cli.py --name "Lyttelton" --json
python3 skills/nz-christchurch-boat-ramps/scripts/cli.py --name "Purau" --json
python3 skills/nz-christchurch-boat-ramps/scripts/cli.py --address "50 Esplanade, Sumner" --council-owned --json
python3 skills/nz-christchurch-boat-ramps/scripts/cli.py --material wood --json
python3 skills/nz-christchurch-boat-ramps/scripts/cli.py --limit 20 --page 2 --format geojson
```

- Place is the best search: `--lat` with `--lon`, `--address` or `--bbox
  west,south,east,north`. `--radius` is up to 50000 metres, default 5000. Results
  come nearest first in a straight line, which can be across the harbour.
- `--name` looks in the site, description and comment. The council names many sites
  by street, and ramps in Akaroa are under the name of their bay, so also search by
  place. An unknown name is an error that lists the sites.
- `--council-owned` leaves out ramps held by clubs and other owners.

## Reading the answer

- **Not every record is a public ramp for a trailer boat.** Read `description`,
  `type`, `ownership` and `width_m`. Some are for dinghies or kayaks, and the one in
  Victoria Square is historic. The data has no answer on trailer use.
- **`In Service` does not mean open or safe today.** The register knows nothing of
  tides, depth, silt, damage, fees or parking.
- `ownership` `Private` with `owner_type` such as `Lessee` or `Scouts` is a club or
  another owner. The council does not say here who may use it.
- **Give `surveyed`.** Most surveys are from 2008 to 2020 and the newest is January
  2025, so answers carry a `STALE` warning.
- `length_m` and `width_m` are often null, which means not recorded.
- `material` can be `Unknown` while the description says concrete or timber.
- An empty answer does not show that there is no ramp.

For fees in Coromandel, or ramps in Tauranga and Bay of Plenty, use
`coromandel-boat-ramp-fees`, `tauranga-boat-ramps` or `bay-of-plenty-boat-ramps`.

Data: [Christchurch City Council, Boat Ramp (OpenData)](https://www.arcgis.com/home/item.html?id=addeaeb8964443f79385f24d0dead38a),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the council.
See [references/source-notes.md](references/source-notes.md) for fields and limits.

---
name: adelaide-metro-facilities
description: "Find Adelaide Metro park and ride, accessible parking, bike cages, lockers, public toilets and metroCARD sales or recharge points in South Australia by name, address or map area. Directory listings only. No live capacity, fees, hours, availability or transactions."
license: MIT
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Adelaide Metro, Department for Infrastructure and Transport, South Australia"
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
  thecolab.source_url: "https://www.adelaidemetro.com.au/how-to-use-public-transport/retailers-and-facilities"
  thecolab.allowed_domains: "www.adelaidemetro.com.au,search.adelaidemetro.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Adelaide Metro facilities

Use the [retailer and facility map](https://www.adelaidemetro.com.au/how-to-use-public-transport/retailers-and-facilities). Run from the skill folder.

```bash
python3 scripts/cli.py park-ride --search Crafers
python3 scripts/cli.py bike-cage --bbox 138.69,-34.84,138.70,-34.83 --format geojson
python3 scripts/cli.py buy --search "Fulham Gardens" --json
```

- Pick one service from `park-ride`, `parking`, `accessible-parking`, `bike-cage`, `bike-locker`, `toilet`, `buy` or `recharge`. The last two select metroCARD retailers. Parking labels are distinct. A car park listing alone does not establish a Park 'n' Ride facility.
- Optional filters combine case-insensitive text in the name or address and a WGS84 box in west,south,east,north degrees. GeoJSON has longitude first. Omit filters for all listings with that service. No match or invalid input exits 2. No match with unreadable recharge labels among the filtered listings exits 6. A verified empty finder exits 0.
- Give name, address, categories, source URL and UTC retrieval time. The index is undated. Availability, opening hours, accessible bay counts and current services are unknown. Preserve warnings and `unverified_labels`. Report `partial` and `unverified_matches` when malformed recharge labels prevent confirmation. These totals count listings, including shared locations.
- [robots.txt](https://search.adelaidemetro.com.au/robots.txt) disallows automated access to this path; check that your use is allowed. The site can refuse cloud connections. Run from a home connection if blocked. Stop on rate limits.

Credit Adelaide Metro, Department for Infrastructure and Transport, South Australia. [Copyright terms](https://www.adelaidemetro.com.au/copyright-and-privacy) state [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/), excluding the piping shrike emblem, images and trademarked material. Third-party rights may apply. The CLI and fixture select and reformat public map fields.

See [source notes](references/source-notes.md). `scripts/provenance.py` supplies metadata. Checks are in `scripts/test_contract.py` and `scripts/smoke_test.py`.

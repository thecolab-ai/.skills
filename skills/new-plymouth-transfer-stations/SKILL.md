---
name: new-plymouth-transfer-stations
description: "Look up New Plymouth District, New Zealand transfer station hours, addresses, public holiday rules, waste restrictions and council landfill and green waste fees by load, including published waiver criteria. Excludes Enviro NZ prices and live opening status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "taranaki"
  thecolab.place: "new-plymouth"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "New Plymouth District Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.npdc.govt.nz/zero-waste/recycling-and-rubbish-collection/transfer-stations/"
  thecolab.allowed_domains: "www.npdc.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Plymouth District transfer stations

Read the [NPDC directory](https://www.npdc.govt.nz/zero-waste/recycling-and-rubbish-collection/transfer-stations/)
from this folder. Omit the filter to list all stations or give a complete
place name, station title, street name or address. Road and Street accept
Rd and St. Matching ignores case, macrons, quote style and dash style.

```bash
python3 scripts/cli.py --station Tongaporutu
python3 scripts/cli.py --station "Colson Rd"
python3 scripts/cli.py --station "New Plymouth" --json
```

- Report the operator, address, regular hours, closure days and site
  notes. Include the public holiday rule for actual and observed dates.
  Hours are local New Zealand time (Pacific/Auckland). The directory has
  no hours update date. Opening today is unknown.
- The council fee year is `meta.latest_data`. Include the table scope,
  NZD amounts, load description and units. Keep landfill and green waste
  separate. Blank and dash cells are unknown. For waiver questions
  quote the advance notice and relevant criteria with exceptions from
  `meta.council_schedule.waiver`. Do not calculate fees or judge eligibility.
- The New Plymouth site is operated by Enviro NZ and has separate prices.
  A lookup for it omits `meta.council_schedule`. Elsewhere the table gives
  district rates. Check each site's notes for exceptions. For example,
  Tongaporutu excludes green waste and has separate after-hours arrangements.
  A listed rate does not establish that the station accepts the load.
- Retain the source link, UTC retrieval time, safety text and relevant
  restrictions. Report returned versus total stations. Report any
  `skipped_count` and `skipped` names from `meta` for stations and from
  `meta.council_schedule` for fees. Missing prices remain unknown.

[Council website terms](https://www.npdc.govt.nz/terms-and-conditions/)
limit reproduction, storage and use to personal, informational and
non-commercial purposes. Other copying or use requires written permission.
Credit © New Plymouth District Council. See [source notes](references/source-notes.md).

Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
JSON uses `scripts/provenance.py`.

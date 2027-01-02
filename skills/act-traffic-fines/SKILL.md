---
name: act-traffic-fines
description: "Check Canberra and ACT, Australia traffic and camera infringement counts and penalty totals by day or month, offence, camera code or vehicle registration state. Flags missing amounts. Excludes parking, personal fines, payments and current penalty rates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "transport"
  thecolab.source_owner: "ACT Government"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.data.act.gov.au/d/vr9h-djj8"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT traffic fines

Look up recorded infringements in the Australian Capital Territory by offence date.
Use the ACT calendar (Australia/Sydney, including daylight saving).

```bash
python3 scripts/cli.py 2026-11 --camera 1002
python3 scripts/cli.py 2026-11-01 --state NSW --match mobile --json
python3 scripts/cli.py 2026-11 --json
```

Use YYYY-MM or YYYY-MM-DD. Camera and registration state codes match exactly after uppercasing.
Registration state refers to the vehicle. Camera codes can need cleaning and TRF_TIN has no linkable camera location.
Use `--match` for a case-insensitive substring in the offence description or infringement type.

Each group reports infringement counts and Australian dollars for its published rows.
One row can include multiple infringements. `known_penalty_aud` sums reported amounts only.
Never present it as the full total if `total_penalty_aud` is null. Amounts say nothing about payments.
Check `meta.matched_totals`, `partial`, warnings and the latest published offence date before quoting figures.
The data does not establish an absence of offences on days with no records.

[ACT Government source and licence](https://www.data.act.gov.au/d/vr9h-djj8).
© Australian Capital Territory, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Data grouped, filtered and reformatted. See [source notes](references/source-notes.md).

The ACT data portal’s robots.txt asks for one second between requests.

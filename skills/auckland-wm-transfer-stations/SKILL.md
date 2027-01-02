---
name: auckland-wm-transfer-stations
description: "Check Auckland WM New Zealand transfer station addresses, prices, regular and holiday opening hours at North Shore, Papakura or East Tamaki. Includes refuse and green waste weight bands, extras, exclusions and payment conditions. No cost estimates or live opening check."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Waste Management NZ Limited"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.wm.nz/my-region/auckland/"
  thecolab.allowed_domains: "www.wm.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WM transfer stations in Auckland

Read one of the three station pages linked from [WM Auckland](https://www.wm.nz/my-region/auckland/).

```bash
python3 scripts/cli.py north-shore --json
python3 scripts/cli.py east-tamaki
python3 scripts/cli.py "East Tāmaki" --json
python3 scripts/cli.py papakura --json
```

Use the station key or quote the station name. `site_details` lists the
published address, contact details and any weighbridge phone notice.
Cite the station, source URL and UTC retrieval time. WM gives no schedule
revision date. Quote the regular hours in Pacific/Auckland time together with
any relevant holiday notices. Notices may be undated or conflict with regular
public holiday hours. Do not infer the year or say a station is open now.

Keep the full weight band, material, NZD price and GST, payment and acceptance
conditions together. Refuse and green waste footnote marks refer to the
conditions below the price table. A null cleanfill price means unknown.
Preserve minimum and per-tonne wording even where both appear on one line.
Do not estimate costs or assume a load will be accepted.

JSON includes a single station in `results`. Report any `meta.partial` and
`skipped` labels alongside the counts of readable price and hours rows.
If all regular hours rows are unreadable, report the verified prices and
state that regular hours are unknown.
Each page is unpaged. No returned holiday notice means no notice found.
Invalid stations return 2, access refusals 4, network failures 5 and
unverified schedules 6.

Copyright 2021 Waste Management NZ Limited. [Terms and conditions](https://www.wm.nz/terms-and-conditions/)
link to the Website Privacy Policy. No open licence or commercial reuse grant
was identified. See [source notes](references/source-notes.md).

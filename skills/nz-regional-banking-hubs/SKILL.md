---
name: nz-regional-banking-hubs
description: "Find New Zealand regional banking hub and standalone Smart ATM addresses, published opening hours, services, lobby access and ASB banker days by town. No full branch directory, live availability or appointment booking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "ASB Bank Limited"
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
  thecolab.source_url: "https://www.asb.co.nz/banking-with-asb/regional-banking-hubs.html"
  thecolab.allowed_domains: "www.asb.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ regional banking hubs

ASB’s [robots.txt](https://www.asb.co.nz/robots.txt) sets `Disallow: /` for
many automated agents including Python-urllib, httplib, Wget and `*Fetch*`.
Check that your use is permitted before running this lookup.

Read [ASB’s directory](https://www.asb.co.nz/banking-with-asb/regional-banking-hubs.html)
for the shared regional hubs and separate Banking Hub ATMs. Match a
listed town exactly, ignoring case and macrons. Omit the town for all sites.

```bash
python3 skills/nz-regional-banking-hubs/scripts/cli.py
python3 skills/nz-regional-banking-hubs/scripts/cli.py --town Opotiki --json
python3 skills/nz-regional-banking-hubs/scripts/cli.py --town Ōpunake --json
```

- Report the address, site type, services and schedule in Pacific/Auckland.
  Keep `hub_hours` separate from `atm_access`. A null schedule is unknown. Check warnings for
  changed fields and skipped sites. Do not infer access from the hub opening times.
- `asb_banker_day` concerns advance appointments for ASB video consultations
  only. Other banks’ services can differ. No bookings or transactions.
- The listing gives no update date. `latest_data` is null. Include
  `meta.notice`, the source URL and UTC retrieval time. Current availability,
  outages and holiday changes are unknown. `total` counts all listings on
  the single page and `returned` counts matches.

See [ASB’s terms](https://www.asb.co.nz/documents/terms-and-conditions.html).
No open licence or commercial reuse grant identified. Credit ASB Bank Limited
and confirm permission before redistribution. The fixture uses synthetic
locations and schedules. See [source notes](references/source-notes.md).

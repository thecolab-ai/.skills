---
name: timaru-metro-fares
description: "Look up Timaru Metro bus fares in South Canterbury, New Zealand for MyWay on demand, school services and Temuka via Washdyke, including posted cash, Metrocard and concession conditions. No bookings, eligibility checks or Christchurch fares."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "timaru"
  thecolab.category: "transport"
  thecolab.source_owner: "Metro Timaru"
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
  thecolab.source_url: "https://timaru.metroinfo.co.nz/fares/"
  thecolab.allowed_domains: "timaru.metroinfo.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# Timaru Metro Fares

Choose one South Canterbury service. Run from this directory.

```bash
python3 scripts/cli.py myway
python3 scripts/cli.py school
python3 scripts/cli.py temuka --json
```

Read prices as NZD per fare. Include the payment method and relevant
conditions in any answer. MyWay has a single fare column and separate
onboard payment rules. School and Temuka use different column orders.
Keep Free and N/A distinct.

Temuka's child fare table includes 18 but its Metrocard note says under
18. Its preschool note says no card is required while an earlier sentence
mentions a Metrocard. Return both statements and leave eligibility unresolved.
Off-peak concessions do not establish which days a bus operates.

JSON includes all rows in the selected fare table, row counts, source URL,
UTC retrieval time, currency, selected conditions and completeness. Times
use Pacific/Auckland. The tables are undated. No future changes, timetable,
account details, payment transactions or personal eligibility checks.
Invalid service exits 2, access refusals 4, network failures 5 and changed
or incomplete tables 6.

[Metro copyright](https://timaru.metroinfo.co.nz/copyright/) permits personal,
informational and non-commercial use only. Other copying or use requires
written permission. See [source notes](references/source-notes.md).

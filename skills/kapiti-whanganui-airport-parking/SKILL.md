---
name: kapiti-whanganui-airport-parking
description: "Check Whanganui and Kāpiti Coast Airport (Paraparaumu) parking fees in NZ, short stay limits, long term gate hours and payment methods. No cost estimates, bookings or live access status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington,manawatu-whanganui"
  thecolab.category: "transport"
  thecolab.source_owner: "Whanganui Airport and Kāpiti Coast Airport"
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
  thecolab.source_url: "https://www.whanganuiairport.co.nz/passenger-info/airport-parking"
  thecolab.allowed_domains: "www.kapiticoastairport.co.nz,www.whanganuiairport.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Kāpiti and Whanganui airport parking

From this directory, choose the airport for published passenger parking
rates, payment and access conditions.

```bash
python3 scripts/cli.py kapiti --json
python3 scripts/cli.py whanganui
```

- [Kāpiti Coast Airport](https://www.kapiticoastairport.co.nz/Flight-Information.php) in
  Paraparaumu lists short-stay hourly charges and cap, long-stay rate,
  payment restrictions and **typical** long-term gate hours. Flight and
  holiday changes can override them. Always include the gate conditions.
- [Whanganui Airport](https://www.whanganuiairport.co.nz/passenger-info/airport-parking) separates
  short-term parking from drop-off. Keep the 24-hour or part-period
  basis, annual option and payment restrictions distinct.
- Dollars are NZD by context. Times are local to the airport
  (Pacific/Auckland). Both pages are undated. The current rate, available
  spaces and current gate status are unknown. No calculations or bookings.
- JSON includes rates and metadata with airport source URL, UTC retrieval
  time, payment and access conditions, row count and page completeness.
  Bad input exits 2, access refusals and limits 4, network failures 5
  and unverified or incomplete rates 6.

© Whanganui Airport. No open licence found. © Kapiti Coast Airport.
The [Kāpiti footer](https://www.kapiticoastairport.co.nz/Flight-Information.php) requires
written permission from the company directors for reproduction and
disclaims reliance on the site's contents. Its
[robots.txt](https://www.kapiticoastairport.co.nz/robots.txt) allows
general access, excludes named bots and prohibits AI training. Check
that your use is permitted. See [source notes](references/source-notes.md).

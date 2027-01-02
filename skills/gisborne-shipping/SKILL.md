---
name: gisborne-shipping
description: "Read Eastland Port’s Gisborne shipping schedule in Tairāwhiti, New Zealand. Find vessels listed in port, expected arrivals, cruise ship calls and departed vessels by name, with published times, ports, cargo, berths and passenger figures where shown. No live tracking, navigation or berth booking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "gisborne"
  thecolab.place: "gisborne"
  thecolab.category: "transport"
  thecolab.source_owner: "Eastland Port"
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
  thecolab.source_url: "https://eastlandport.nz/operations/shipping-schedule"
  thecolab.allowed_domains: "eastlandport.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gisborne shipping

Read Eastland Port’s [shipping schedule](https://eastlandport.nz/operations/shipping-schedule) for a single board. Leave at least ten seconds between requests.

```sh
python3 scripts/cli.py inport
python3 scripts/cli.py cruise --vessel "Seven Seas Explorer" --json
```

- Choose `inport`, `arrivals`, `cruise` or `departures`. These correspond to vessels listed in port, expected arrivals, cruise arrivals and departed vessels. Boards overlap. Never add their counts together. The optional vessel name matches a case-insensitive substring.
- Preserve the original heading, last update and warnings. The in-port heading can carry a later date than the schedule update. Actual movements and current positions are unknown. This is unsuitable for navigation.
- Times use DD/MM/YYYY HH:MM. Pacific/Auckland is an assumption based on the port location. The update stamp uses AM/PM. Interpret Today and Yesterday relative to the dated in-port heading. Without that heading the relative update date is unknown. Retrieval uses UTC.
- Keep the published column names. ETA and ETD are estimates. POB is a separate field and appears **before ETA** on the cruise board. Passenger figures are listed counts, with no assurance of actual occupancy. Berth numbers are identifiers. A blank is unknown. The anchor icon is omitted.
- JSON includes the selected board’s row count before filtering, the matching count, source URL and timestamps. Coverage is partial because the schedule horizon and freshness cannot be established. No match cannot establish that a vessel is absent.

## Rights and checks

The [schedule footer](https://eastlandport.nz/operations/shipping-schedule) says © Eastland Port, all rights reserved. The [terms of service](https://eastlandport.nz/operations/terms-of-service) link to port operations documents. No open licence was found for this schedule. Credit Eastland Port and link to it. The code licence does not cover the schedule. [robots.txt](https://eastlandport.nz/robots.txt) requests a ten-second crawl delay.

See [source notes](references/source-notes.md) for parsing and error handling. JSON uses `scripts/provenance.py`. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live fetch.

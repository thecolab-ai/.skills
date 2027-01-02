---
name: act-vehicle-fees
description: "Look up ACT, Australia vehicle inspection, re-examination, transfer, late transfer, establishment and re-registration fees. Returns Access Canberra amounts and restrictions. Excludes ongoing registration, stamp duty, booking and total calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "transport"
  thecolab.source_owner: "Access Canberra © Australian Capital Territory"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.accesscanberra.act.gov.au/driving-transport-and-parking/vehicle-and-transport-related-fees/transferring-vehicle-registration-fees"
  thecolab.allowed_domains: "www.accesscanberra.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT vehicle inspection and transfer charges

Run from the skill folder. Each command reads one page. Leave at least 20 seconds between requests per [robots.txt](https://www.accesscanberra.act.gov.au/robots.txt).

```bash
python3 scripts/cli.py transfer
python3 scripts/cli.py inspection --json
```

- [Transfer fees](https://www.accesscanberra.act.gov.au/driving-transport-and-parking/vehicle-and-transport-related-fees/transferring-vehicle-registration-fees) include changes of operator, late transfer, establishment and re-registration. Quote the full conditions in `meta.conditions`, including when the late fee is additional, the exception and the refund restriction.
- [Inspection fees](https://www.accesscanberra.act.gov.au/driving-transport-and-parking/vehicle-and-transport-related-fees/vehicle-inspection-fees) include trailers, identity checks and re-examinations. Preserve vehicle type, gross vehicle mass in tonnes, timing, location and engineering certificate requirements. Do not generalise a Nil fee beyond its stated condition.
- Either command accepts `--json`. Give the full item, AUD fee, as-at date in Canberra, UTC retrieval time, source URL and any skipped rows. Fees may change without notice. These schedules exclude annual registration totals, motor accident insurance, duty and numberplate charges. No bookings or eligibility decisions.
- When `partial` is true, report `skipped` rows and `unconfirmed_categories`. A missing category can refer to an unreadable row already counted in the total.
- Requires Australia/Sydney time zone data. Access may intermittently return HTTP 403. No fees are confirmed on failure. See [source notes](references/source-notes.md).

Credit Access Canberra, © Australian Capital Territory, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Copyright and disclaimer](https://www.accesscanberra.act.gov.au/copyright-and-disclaimer) excludes third-party material, some branding and separately licensed content. Fee tables selected and whitespace normalised.

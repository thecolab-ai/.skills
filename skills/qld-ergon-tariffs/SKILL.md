---
name: qld-ergon-tariffs
description: "Look up regional Queensland, Australia household electricity charges by Ergon Energy tariff number. Includes flat, time of use, Solar Sharer tiers, demand and controlled-load access hours. Excludes South East Queensland offers, bills and recommendations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Ergon Energy Retail"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.ergon.com.au/retail/residential/tariffs-and-prices/residential-tariffs"
  thecolab.allowed_domains: "www.ergon.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Regional Queensland household electricity tariffs

Read the two current [Ergon Energy Retail tables](https://www.ergon.com.au/retail/residential/tariffs-and-prices/residential-tariffs)
with `scripts/cli.py`. Covers regional Queensland households only.

```bash
python3 skills/qld-ergon-tariffs/scripts/cli.py --json
python3 skills/qld-ergon-tariffs/scripts/cli.py --tariff 12F --json
python3 skills/qld-ergon-tariffs/scripts/cli.py --tariff 31 --json
```

- Omit the tariff to list all readable rows. Primary codes include 11, 12D,
  12E (Solar Soaker), 12F (Solar Sharer) and 14C. Retain the meter
  requirement, daily fee and every period. The source has omitted the
  unit for the 12D peak amount. Keep its warning when present.
- Preserve both Solar Sharer tiers and the usage threshold. Include the
  separate 14C peak demand amount in AUD per kW per day with its measurement
  basis. No cost estimates, advice or eligibility decisions.
- Economy tariffs 31 and 33 show controlled supply for specific appliances.
  Minimum access hours give no fixed switching schedule.
- Output is JSON, compact with `--json`. Prices are Australian dollars
  including GST as marked. Usage is per kWh where printed. Times are AEST
  (UTC+10 year-round). Retrieval is UTC and latest_data is the listed
  tariff start date. Quote `meta.warning` for future or older schedules
  and any unreadable rows. `total` includes skipped rows.

## Terms

[Ergon's terms of use](https://www.ergon.com.au/retail/legal-info/terms-of-use)
disclaim reliance and require written agreement for use of EQL Group
intellectual property. No general licence for redistribution or commercial
reuse verified. The CLI reads public pricing facts only. It never uses
the login portals, where automated extraction requires written consent.
See [source notes](references/source-notes.md) for limitations.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for live checks.

Ergon’s robots.txt excludes /api/ but allows the public pages used here.

---
name: whangarei-parking
description: "Read Whangārei, New Zealand central city parking zone fees, time limits, paid hours, public holiday rules and monthly concession prices by carpark. No vacancies, street matching or payment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.place: "whangarei"
  thecolab.category: "transport"
  thecolab.source_owner: "Whangarei District Council"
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
  thecolab.source_url: "https://www.wdc.govt.nz/Services/Roads-and-Transportation/Carparks"
  thecolab.allowed_domains: "www.wdc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Whangarei Parking

Look up [Whangarei District Council parking charges](https://www.wdc.govt.nz/Services/Roads-and-Transportation/Carparks) for the central city.

```bash
python3 scripts/cli.py zones --json
python3 scripts/cli.py zones --zone 3
python3 scripts/cli.py monthly Railway --json
python3 scripts/cli.py monthly
```

- With `zones`, choose zone 1, 2 or 3 or omit the option for all. Keep the unit, paid hours, time limit and public holiday rule together. Use the linked PDF for boundaries.
- With `monthly`, match part of a concession carpark name with or without macrons. These are published rates for limited cards. Availability is unknown.
- Fees are NZD and times are Pacific/Auckland. The fee schedule is undated. JSON gives `latest_data: null`, UTC retrieval, matched and listed counts, and page-specific notices. Repeat any offer's dates, location and conditions. Notices may have expired. They never override a rate in the output.
- Check posted signs and the source for exemptions. This lookup omits mobility, senior and motorcycle schemes. It cannot determine a street's zone, individual eligibility, a parking bill or availability.
- Invalid or unmatched filters exit 2, access refusals 4, network failures 5 and changed or incomplete schedules 6.

© Whangarei District Council. The [copyright statement](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright) limits reproduction, storage and use to personal, informational and non-commercial purposes. Other copying or republication requires prior written permission. See [source notes](references/source-notes.md).

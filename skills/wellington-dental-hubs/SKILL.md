---
name: wellington-dental-hubs
description: "Find Bee Healthy children's dental hubs in Wellington, Lower Hutt, Upper Hutt, Porirua and Kāpiti, New Zealand. Returns addresses, published opening notices, appointment hours and contact numbers. No bookings, real-time opening or clinical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.category: "health"
  thecolab.source_owner: "Health New Zealand | Te Whatu Ora"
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
  thecolab.source_url: "https://www.healthnz.govt.nz/hospitals-services/hospitals/wellington-hutt-and-kapiti/bee-healthy-regional-dental-service/clinics-open-this-week"
  thecolab.allowed_domains: "www.healthnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bee Healthy dental hubs

Read [Health NZ’s Wellington hub tables](https://www.healthnz.govt.nz/hospitals-services/hospitals/wellington-hutt-and-kapiti/bee-healthy-regional-dental-service/clinics-open-this-week).
[robots.txt](https://www.healthnz.govt.nz/robots.txt) disallows automated access to this path.
Check that your use is allowed. Run from this skill folder.

```bash
python3 scripts/cli.py --search "Lower Hutt"
python3 scripts/cli.py --search Titahi --json
python3 scripts/cli.py --search Kapiti
```

Search matches any part of an area, clinic or address, ignoring case
and macrons. Omit the filter for the whole page. There is no paging.

- Give the clinic’s opening text with the general notices and page update
  date. Keep yearless dates as printed. Report local NZST/NZDT and UTC
  retrieval time. Weekly or holiday details may have expired.
- Appointment hours differ from call centre hours. Opening text does
  not establish walk-in access, available slots, eligibility or fees.
  This covers hub locations only. It excludes urgent care arrangements,
  bookings, mobile services and clinical advice.
- Credit © Health New Zealand | Te Whatu Ora or the Crown. Indicate
  filtering and formatting. [Copyright terms](https://www.healthnz.govt.nz/copyright)
  specify [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except
  photos, illustrations, logos and identified third-party works.

See [source notes](references/source-notes.md).

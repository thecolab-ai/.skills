---
name: nsw-mooring-fees
description: "Check New South Wales private mooring renewal and priority wait list fees by area, Port Kembla berthing fees, commercial mooring categories and service charges. No vacancy data, applications or fee calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "NSW Government"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.nsw.gov.au/driving-boating-and-transport/using-waterways-boating-and-transport-information/mooring-type-licence-and-fees/mooring-fees-and-charges"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW mooring fees

Read [Mooring fees and charges](https://www.nsw.gov.au/driving-boating-and-transport/using-waterways-boating-and-transport-information/mooring-type-licence-and-fees/mooring-fees-and-charges). Choose `private`, `wait-list`, `port-kembla`, `commercial` or `other`. Omit the table for all charges.

```bash
python3 skills/nsw-mooring-fees/scripts/cli.py private --json
python3 skills/nsw-mooring-fees/scripts/cli.py port-kembla
python3 skills/nsw-mooring-fees/scripts/cli.py commercial --json
python3 skills/nsw-mooring-fees/scripts/cli.py --json
```

- Quote the table, exact item or length band in metres, rate area and amount in AUD. Keep per-metre additions and per-site charges distinct. Do not select an area, round a length or calculate a fee.
- Keep the private renewal term, GST and concession notes with private fees only. Port Kembla Boat Harbour has its own priority wait list charge. Other billing periods and eligibility are unknown. No mooring availability, bookings or transactions.
- Include the source URL, page modification date (NSW local, Australia/Sydney), UTC retrieval time, warning and any skipped items. The page has no stated fee effective date. See [source notes](references/source-notes.md).

© State of New South Wales. For current information go to www.nsw.gov.au. [NSW copyright](https://www.nsw.gov.au/nsw-government/about-website/copyright) generally permits reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exceptions including government marks and third-party material. Tables and notes are extracted and reformatted.

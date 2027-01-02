---
name: launceston-car-parks
description: "Look up Launceston, Tasmania, Australia council car park prices, free parking periods, access hours, early bird rules, parking machine rates and bay counts by location. Includes dated special notices. No live spaces or cost calculation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.place: "launceston"
  thecolab.category: "transport"
  thecolab.source_owner: "City of Launceston"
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
  thecolab.source_url: "https://www.launceston.tas.gov.au/Roads-and-Parking/Parking/Parking-Locations-and-Fees"
  thecolab.allowed_domains: "www.launceston.tas.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Launceston council parking

Read [Parking Locations and Fees](https://www.launceston.tas.gov.au/Roads-and-Parking/Parking/Parking-Locations-and-Fees)
from this folder. Optionally filter by a case-insensitive substring in
the location heading. St and Rd abbreviations and the Seaport and
Cimetiere spellings from the free parking notices also work. Quote
the returned heading. Search for Memorial Hall separately from the
Leisure and Aquatic Centre.

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py --name "Elizabeth Street"
python3 scripts/cli.py --name Inveresk --json
```

- Give the full location name and relevant details with their conditions.
  Distinguish access times, charging hours, duration limits, early bird
  requirements, EV charges and after-hours fees. Keep the printed units.
  Prices are assumed AUD and times local to Tasmania (Australia/Hobart).
- Include relevant `notices_and_free_parking` text. Notices can include
  past dates. Keep dates, named locations and exclusions together.
  Do not extend an exception to other dates. Treat `parking_machines`
  separately from car park rates.
- Report any location warning. Northern Inveresk has shown an ambiguous
  morning end time. Quote it as printed. No price calculation, live
  occupancy, bookings or confirmation of access on a particular date.
- Cite the council URL and UTC retrieval time. The page has no known
  revision date. Report the returned and total location counts and any
  named skips if `partial`. Exit 2 means invalid input or no match,
  4 blocked or limited, 5 network failure and 6 unverifiable data.

The [City of Launceston disclaimer](https://www.launceston.tas.gov.au/Council-Region/Disclaimer-and-Copyright)
warns that information may contain errors or be out of date. No open
reuse licence identified. Attribute the City and check permission before
reproducing material. See [source notes](references/source-notes.md).

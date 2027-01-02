---
name: nz-parking-rentals
description: "Find weekly and monthly parking rentals advertised on Carparks.nz in New Zealand by listing location, price period or amenities. Returns advertised NZD rents, links and published space counts, including owner listings where counts are unknown. No hourly parking, bookings or live occupancy."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Carparks.nz"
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
  thecolab.source_url: "https://carparks.nz/?view=list"
  thecolab.allowed_domains: "carparks.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand parking rentals

Run from the skill folder with Python 3.10+ and internet access.

```bash
python3 scripts/cli.py --period monthly
python3 scripts/cli.py --query "Te Aro" --amenity CCTV --json
python3 scripts/cli.py --json
```

Search [Carparks.nz rental ads](https://carparks.nz/?view=list). Location
matches part of the advertised title, allowing common abbreviations such as St for Street and Mt for Mount. Check the returned wording because spellings vary. Filters ignore case, accents, quotes and dash styles.
Choose weekly or monthly. Repeat `--amenity` to require all visible tags
from Covered, Uncovered, CCTV, Power, Secured, Garage, Gate and EV charger.
A location absent from the chosen period in a complete populated list exits 2.

Report NZD rent with its original period, the listing link, list source
and UTC retrieval time. Listing dates are unknown. Individual bays can
differ in price, terms, start date or amenities. Owner advertisements
omit counts. Even explicit availability counts can include future spaces.
Never infer current vacancy, a complete fee or an hourly offer.

The total counts ads before filtering. A separate footer count, when present,
may differ. Keep separate ads at one address. When `partial_amenities`
is positive, some matching location and period cards have unnamed additional
tags. Amenity-filtered results may then be incomplete. Missing tags are
unknown. Return listing facts only. No enquiries or applications.

© Carparks.nz. See the [privacy policy](https://carparks.nz/privacy).
No open licence or commercial reuse grant identified. See [source notes](references/source-notes.md).

Current cards omit total spaces. Report `skipped_count` and `skipped` (ad IDs or card positions) and treat filtered results as partial. The site’s robots.txt excludes /api/ and permits the public list.

An intact empty grid with zero results and zero footer count exits 0. Missing or conflicting lists exit 6. A filter miss exits 2 on complete data or 6 if unreadable ads or unnamed amenities could hide a match.

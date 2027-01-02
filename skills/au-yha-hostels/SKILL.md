---
name: au-yha-hostels
description: "Find YHA Australia hostels in a state by name or place, then read published reception, check-in and checkout hours, addresses and facilities. Excludes room availability, rates and bookings."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "YHA Australia"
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
  thecolab.source_url: "https://www.yha.com.au/hostels/"
  thecolab.allowed_domains: "www.yha.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# YHA Australia hostel arrivals

Use Python 3.10+ and network access in this folder. Read the
[YHA Australia disclaimer](https://www.yha.com.au/disclaimer/) first.
All rights reserved. Commercial reproduction, recording, transmission
or storage requires prior written permission from the copyright holder.

```sh
python3 scripts/cli.py --state NSW --query Sydney --json
python3 scripts/cli.py --state NSW --hostel thredbo --json
python3 scripts/cli.py --state WA --hostel fremantle-backpackers-hostel --json
```

Choose one state (NSW, QLD, SA, TAS, VIC or WA). The optional `--query`
matches part of a name or location ignoring case. Return the listing links
and use the exact `hostel` value with `--hostel` to read one property.
All output is JSON. No rates, live availability, bookings or account access.

Keep `property` with `reception`, `check_in` and `check_out`. Listings may
include future openings. Preserve seasonal and after-hours conditions.
Times are local to the property, including daylight saving where applicable.
QLD and WA have no daylight saving. Facilities are the labels YHA publishes.
An unlisted amenity is unknown. The pages have no update date. Report the
source link and UTC retrieval time, leaving the age of the listing unknown.

The state page has no pagination. `meta.total` counts all cards there.
`returned` counts matches. Report `partial` results with skipped positions
and reasons. Exit 2 means invalid input or no match, 4 blocked, 5 unavailable
and 6 a page or match that cannot be verified. See [source notes](references/source-notes.md).

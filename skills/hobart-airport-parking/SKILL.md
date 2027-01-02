---
name: hobart-airport-parking
description: "Look up published parking prices by duration and car park at Hobart Airport (HBA), Tasmania, Australia. Includes free periods, additional day rates and terminal walking times and distances. No online quotes, availability, bookings or cost calculations."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.place: "hobart"
  thecolab.category: "transport"
  thecolab.source_owner: "Hobart International Airport Pty Ltd"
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
  thecolab.source_url: "https://hobartairport.com.au/travellers/transport-and-parking/parking/"
  thecolab.allowed_domains: "hobartairport.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hobart Airport parking

Run from the skill folder with Python 3.10+ and network access.

```sh
python3 scripts/cli.py --park 'Long Term'
python3 scripts/cli.py --json
```

Omit `--park` for all car parks. A case-insensitive name fragment
such as `term` can match multiple columns. Full labels such as
`Long Term Car Park` work too. Return the airport's duration
labels and dollar amounts (assumed AUD) or FREE verbatim. Keep "1 day"
as published. The table leaves exact boundary times and the effective date
unspecified. It cannot establish an online quote or total for a stay.

Cite the [airport table](https://hobartairport.com.au/travellers/transport-and-parking/parking/#parking-prices),
page modification time (`latest_data`) and UTC retrieval time.
Report warnings, any partial results and skipped rows or prices.
Quote `walk_time` and `terminal_distance` from the airport’s parking options
when relevant. Null means the label could not be verified. No booking or personal details are used.

© Hobart International Airport Pty Ltd. The [website disclaimer](https://hobartairport.com.au/disclaimer/)
says information may change without notice and disclaims responsibility for
accuracy or currency. No open licence or commercial reuse grant was found.
See [source notes](references/source-notes.md).

Robots.txt excludes /search/ and does not disallow the parking page.

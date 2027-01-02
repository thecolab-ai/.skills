---
name: avalon-airport-parking
description: "Check published drive-up, pre-book and Online Saver parking prices at Melbourne Avalon Airport (AVV), Victoria, Australia. Includes free periods and additional day rates. No bookings, quotes or cost calculations."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "avalon"
  thecolab.category: "transport"
  thecolab.source_owner: "Avalon Airport Pty Ltd"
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
  thecolab.source_url: "https://avalonairport.com.au/parking/"
  thecolab.allowed_domains: "avalonairport.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne Avalon Airport parking

Run one command from this folder with Python 3.10+ and network access.
Wait at least three seconds between requests per
[robots.txt](https://avalonairport.com.au/robots.txt).

```sh
python3 scripts/cli.py --option Saver
python3 scripts/cli.py --json
```

Omit `--option` for all columns. Match a case-insensitive name fragment
such as `Terminal` to see both terminal options. Return the walk time,
duration and listed price (assumed AUD). Keep N/A separate from Free.
Do not infer exact cutoffs or add daily prices. These rates cannot
establish availability, a booking quote or the total for a stay.

Report all warnings. In particular, if the table lists a six-day Saver
price while the description mentions longer stays, six-day availability
is unknown. Name any skipped items and report partial results and counts.
Cite the [airport table](https://avalonairport.com.au/parking/), UTC retrieval
time and page modification date (`latest_data`). Rate effective date unknown.

© Avalon Airport Pty Ltd. The page links to [parking booking terms](https://booking.avalonairport.com.au/terms-and-conditions).
No open licence or commercial reuse grant identified. MIT covers the code.
See [source notes](references/source-notes.md).

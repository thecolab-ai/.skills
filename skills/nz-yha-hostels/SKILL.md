---
name: nz-yha-hostels
description: "Check New Zealand YHA hostel addresses, reception hours, check-in and check-out times and listed facilities by town. No rates, bookings or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "New Zealand Youth Hostel Association"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://yha.co.nz/"
  thecolab.allowed_domains: "yha.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# YHA New Zealand hostels

Read the [YHA directory](https://yha.co.nz/) from the library root with Python 3.10+.

```bash
python3 skills/nz-yha-hostels/scripts/cli.py Whanganui
python3 skills/nz-yha-hostels/scripts/cli.py --json
```

Omit the town for all hostel pages under YHA's two island directories.
Use an exact town, ignoring case and macrons, to filter the response.
All times are local to the hostel (Pacific/Auckland). Always quote reception
conditions with check-in, including any weekend differences and late fees.
An unlisted facility is unknown.

Report the hostel URL, page edit and UTC retrieval time. Some pages have
gone more than a year without edits. Current hours and services remain
unconfirmed. No booking, price, vacancy or membership checks.

[YHA's footer](https://yha.co.nz/) claims copyright for the New Zealand
Youth Hostel Association. The Terms & conditions label has no link on the
checked pages. No open licence or commercial reuse grant was identified.
See [source notes](references/source-notes.md).

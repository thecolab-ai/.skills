---
name: kapiti-island-nature-tours
description: "Read starting prices from Kapiti Island Nature Tours in New Zealand for ferry day trips, guided tours, Wellington return and overnight stays. Includes listed timing and package details. No availability, bookings or live departures."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Kapiti Island Nature Tours"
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
  thecolab.source_url: "https://www.kapitiisland.com/day-trips/"
  thecolab.allowed_domains: "www.kapitiisland.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Kāpiti Island visitor packages

Run from the skill folder. Each command reads one operator page.

```sh
python3 scripts/cli.py day --json
python3 scripts/cli.py guided
python3 scripts/cli.py overnight --json
```

- [Day trips](https://www.kapitiisland.com/day-trips/) include the return ferry,
  DOC permit and welcome talk. Report starting rates per adult and per child.
  Departures are **from** the stated hour. Distinguish time on the island from
  approximate walk durations. Include any seasonal access notes from `walks`.
- [Guided options](https://www.kapitiisland.com/guided-tours/) include Classic
  Day Tour ferry times, crossing and walk durations when shown, and
  approximate Wellington Return shuttle times. The
  price basis is unknown. Do not combine the two starting prices.
- [Overnight](https://www.kapitiisland.com/overnight-experience/) gives rates
  per couple for one night with ferry and permits. Use `meta.inclusions`
  for shared package details and `facilities` for each room. Keep minimums and the
  tent reopening note with the price. Its year is unclear.

Return starting prices as printed in dollars. The pages do not specify
a currency code, effective date or last update. Always include the source
URL, retrieval time (UTC), departure point and warning. Times are local to
Pacific/Auckland. No current prices, availability, precise schedules or
booking access. JSON totals cover the options on the selected page.
Missing fields are unknown. Report `skipped_count` and `skipped` for
unverified options. Changed layouts, blocked pages, invalid sections and
pages without any verifiable options produce errors.

© Kapiti Island Nature Tours. The [terms](https://www.kapitiisland.com/terms-and-conditions/)
state scheduled times are outside the contract and departures depend on
conditions and passenger numbers. No open reuse licence found.
See [source notes](references/source-notes.md).

---
name: new-plymouth-festival-of-lights
description: "Look up New Plymouth’s summer TSB Festival of Lights at Pukekura Park, New Zealand. Find season dates, admission, accessibility, nightly hours, food truck exceptions, dog rules, parking, free bus times and stops. Excludes winter events, the entertainment programme and live cancellations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "taranaki"
  thecolab.place: "new-plymouth"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "New Plymouth District Council"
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
  thecolab.source_url: "https://www.festivaloflights.nz/summer/about/"
  thecolab.allowed_domains: "www.festivaloflights.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Plymouth summer Festival of Lights

Read the [TSB Festival of Lights summer dates](https://www.festivaloflights.nz/summer/about/)
and visitor information from the skill folder.

```bash
python3 scripts/cli.py --topic bus
python3 scripts/cli.py --topic food --json
python3 scripts/cli.py --topic accessibility
python3 scripts/cli.py --topic cost
```

Omit the filter for the five standard topics. Choose `hours`, `food`, `dogs` or
`parking` from the [FAQ](https://www.festivaloflights.nz/summer/plan-your-visit/frequently-asked-questions/)
or `bus` for the [free shuttle and Centre City parking](https://www.festivaloflights.nz/summer/plan-your-visit/free-festival-bus/).

Two further topics are available individually. Use `cost` for general
admission and venue, or `accessibility` for [mobility services, accessible
parking and audio descriptions](https://www.festivaloflights.nz/summer/plan-your-visit/accessibility/).
Keep Christmas Day exceptions, pickup locations and booking conditions
with the mobility service times. No bookings or live availability checks.

- Give both season dates, the topic URL and UTC retrieval time. Times
  are local to New Plymouth (Pacific/Auckland) and prices are NZD.
  If `season_ended`, report historical details only. Next season is unknown.
- Keep exceptions and qualifications with the times, including the direction
  of the first and last buses. Report map links where supplied. Live operation,
  parking availability and changes since publication are unknown.
- Give returned and requested counts. If `partial`, name the skipped topics
  or accessibility sections and treat them as unknown.
  Each topic comes from one unpaged section or
  group of sections.

© TSB Festival of Lights. The [site](https://www.festivaloflights.nz/summer/about/)
links a [privacy statement](https://www.festivaloflights.nz/media/o3apw3jn/privacy-statement.pdf).
No open reuse licence found. Attribute short facts and link to the originals.
See [source notes](references/source-notes.md).

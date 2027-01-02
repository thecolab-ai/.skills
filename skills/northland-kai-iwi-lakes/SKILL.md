---
name: northland-kai-iwi-lakes
description: "Check Kai Iwi Lakes camping fees by age and power option at Pine Beach and Promenade Point, Northland, New Zealand. Includes booking charges, gate closing, space limits and facility notices. No bookings, availability or quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.place: "kaipara"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Kaipara District Council"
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
  thecolab.source_url: "https://kaiiwicamp.nz/campground/pine-beach"
  thecolab.allowed_domains: "kaiiwicamp.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northland Kai Iwi Lakes

Run from this skill folder for Kaipara District Council's [Pine Beach](https://kaiiwicamp.nz/campground/pine-beach)
and [Promenade Point](https://kaiiwicamp.nz/campground/promenade-point) pages
at Taharoa Domain.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --camp pine-beach
python3 scripts/cli.py --camp promenade-point --json
```

Omit `--camp` for both. Camp names such as "Pine Beach" also work.
Report the campground, option, age band and NZD rate per person per night.
Preserve conditions on space allocation, powered
sites and the separate administration charge, including channels and changes.
Include the option’s map link and ice notice where listed.
Quote the facility and gate notices as published (Pacific/Auckland time).
See the [campground rules](https://kaiiwicamp.nz/campground/campground-rules)
for additional restrictions.

Include the page URL and UTC retrieval time. Both pages are undated. The
[council fee schedule](https://www.kaipara.govt.nz/fees-charges) says fees
can change without notice. Actual access, effective dates, availability and
the final amount payable are unknown. No calculations or booking actions.
`total` counts requested campground pages. Report `meta.skipped_count` and the campground,
option and age band in `meta.skipped` for any unreadable prices. Omitted
rates are unknown. A missing page fails the request.

The [council terms](https://www.kaipara.govt.nz/privacy#copyright) reserve
all rights, require clear attribution of links, prohibit subframes and
disclaim accuracy. No commercial reuse permission was found. MIT covers the
code. See [source notes](references/source-notes.md).

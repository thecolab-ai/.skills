---
name: waikato-te-huia
description: "Check Te Huia train planned closures and published fares between Hamilton, Waikato and Auckland, New Zealand. Includes station pairs, Bee Card, child, Community Connect, SuperGold conditions and onboard fares. Excludes real-time running, replacement buses, journey planning and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Waikato Regional Council"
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
  thecolab.source_url: "https://www.tehuiatrain.co.nz/timetables/"
  thecolab.allowed_domains: "www.tehuiatrain.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "gated"
  thecolab.maintainer: "@adam91holt"
---

# Te Huia train

Use one command from this folder to read Waikato Regional Council's published
[planned closures](https://www.tehuiatrain.co.nz/timetables/) or
[fare table](https://www.tehuiatrain.co.nz/fares/).
Some cloud requests encounter a challenge. Run from a home connection if blocked.

```bash
python3 scripts/cli.py closures --json
python3 scripts/cli.py fares --origin Hamilton --destination Strand
python3 scripts/cli.py fares --json
```

Include the source URL, UTC retrieval time, relevant site alerts and counts.
Both pages lack an update timestamp. Read dates and times as Pacific/Auckland.

- `closures` lists all published intervals, which may include past dates.
  Quote the printed date range. An omitted end month gives a null end date
  and increments `meta.incomplete_dates`. Do not guess missing dates.
  Unlisted days and actual service are unknown. This is separate from
  real-time disruption notices and rail replacement arrangements.
- `fares` accepts optional origin and destination filters matching Hamilton,
  Huntly, Pukekohe, Puhinui or Strand, ignoring case. Use only a printed
  direction and station pair. Do not reverse a price or combine legs.
  Quote `meta.local_rule` for trips between Frankton and Rotokauri. That
  separate paragraph applies even though neither is a table label.
- Return NZD amounts with their payment and passenger labels. Preserve
  `meta.conditions` for the application, registration and peak-time rules.
  No effective date is confirmed. Do not infer eligibility or service availability.

Both [council pages](https://www.tehuiatrain.co.nz/fares/) state © Waikato Regional
Council, all rights reserved. No open licence is stated. MIT covers the code.
See [source notes](references/source-notes.md) for parsing and error handling.

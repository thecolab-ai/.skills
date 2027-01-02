---
name: nz-triathlon-events
description: "Search Triathlon New Zealand’s public events calendar by day, race name, venue or address. Find triathlons, duathlons, school races and multisport festivals with dates and event links. No entries, start times or results."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Triathlon New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.triathlon.kiwi/events-calendar"
  thecolab.allowed_domains: "www.triathlon.kiwi,docs.google.com,doc-0c-7s-sheets.googleusercontent.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Triathlon New Zealand events

Run from the skill folder. No filters returns all listings including past dates.
Search matches part of the name, venue or address, ignoring case and macrons.
Combine it with an inclusive NZ calendar date to check multi-day events.

```bash
python3 scripts/cli.py --search Tauranga
python3 scripts/cli.py --on 2027-02-14 --search Kinloch --json
python3 scripts/cli.py --search Pataua --json
```

Report the listed dates, venue, address and website with the source URL and
UTC retrieval time. Keep spelling as published. Null fields are unknown. Dates
are local (Pacific/Auckland), with no start times. Listings can overlap or
describe the same event. Each row counts once. The last event end date
(`latest_data`) is distinct from the unknown update date.

Quote the coverage warning. The complete CSV has no pagination or independent
row count. Coverage of races and cancellations is partial. A missed search
cannot establish that a race is off. No result or unknown filter exits 2.

[Triathlon New Zealand](https://www.triathlon.kiwi/events-calendar) states
“All Rights Reserved” and gives no open data licence. The
[robots file](https://www.triathlon.kiwi/robots.txt) allows search and AI input.
See `references/source-notes.md` for the feed details. JSON envelopes use
`scripts/provenance.py`. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for the fixture and live checks.

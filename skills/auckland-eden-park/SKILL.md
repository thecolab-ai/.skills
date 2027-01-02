---
name: auckland-eden-park
description: "Look up upcoming matches, concerts and special events at Eden Park in Auckland, New Zealand. Search by team, title or tag and return listed dates and official event pages. No ticket availability, bookings or results."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Eden Park"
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
  thecolab.source_url: "https://edenpark.co.nz/events/"
  thecolab.allowed_domains: "edenpark.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Eden Park events

Run `scripts/cli.py` for the venue's current listings. Use `--search` for a
case-insensitive substring in a title or tag, including a team or sport.

```bash
python3 skills/auckland-eden-park/scripts/cli.py --json
python3 skills/auckland-eden-park/scripts/cli.py --search "All Blacks"
python3 skills/auckland-eden-park/scripts/cli.py --search Cricket --json
```

- Quote the venue's date label and link to each event. Dates are inclusive
  Auckland calendar dates (NZST/NZDT). A listing stays visible through its
  last day, even if play has finished. The grid gives no start or gate times.
- Count listings, including separate nights and multi-day cards as published.
  `listed` counts the visible grid, `upcoming` excludes past dates and
  `matches` counts the search results. The venue gives no overall total.
  A missing listing cannot establish a cancellation or a free date.
- `meta.latest_data` is the latest listed end date across the grid. The site
  supplies no calendar update timestamp. `retrieved_at` is UTC.
- The [events page](https://edenpark.co.nz/events/) states © 2025 Eden Park.
  No open reuse licence is shown. Link to the venue and avoid redistributing
  its descriptions or images.

See [source notes](references/source-notes.md) for coverage and errors.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for fixtures
and one live request. The CLI uses `scripts/provenance.py` for JSON output.

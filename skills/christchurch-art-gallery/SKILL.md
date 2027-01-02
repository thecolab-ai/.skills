---
name: christchurch-art-gallery
description: "List public events at Christchurch Art Gallery Te Puna o Waiwhetū, New Zealand. Find gallery tours, talks, family activities and workshops with dates as published, gallery notices and event links. Excludes exhibition listings, bookings and live availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Christchurch Art Gallery Te Puna o Waiwhetū"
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
  thecolab.source_url: "https://christchurchartgallery.org.nz/exhibitions/?section=events"
  thecolab.allowed_domains: "christchurchartgallery.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch Art Gallery events

Run from the skill folder. Allow at least 10 seconds between requests per
[robots.txt](https://christchurchartgallery.org.nz/robots.txt).

```bash
python3 scripts/cli.py list --json
python3 scripts/cli.py list --page 2 --json
python3 scripts/cli.py show daily-guided-tours
```

- Start at [All events](https://christchurchartgallery.org.nz/exhibitions/?section=events).
  Use the returned ID with show. This reads the public event header and any
  displayed session options. Some event URLs remain online after an event.
  Check the current listing first. No bookings or availability checks.
- Include `gallery_notice` alongside recurring schedules. A closure can
  interrupt a daily tour. Preserve yearless and approximate dates as written.
  Do not fill missing times or prices. Dollars are NZD. Dates and times are
  local to Christchurch (Pacific/Auckland). The calendar's displayed current
  date is checked against today. It gives no event update timestamp.
- List returns one page at a time. Follow `next_page` until null. The site gives
  no overall count, so `total` stays null for multi-page lists. Only a
  single-page list is complete in one response. Page numbers can shift.
  Show covers one header. It excludes descriptions and booking conditions.
- Exit 2 indicates bad input or a missing page, 4 blocked or rate limited,
  5 unavailable and 6 changed, stale or incomplete data.

The gallery's [image reproduction terms](https://christchurchartgallery.org.nz/about/reproductions)
require permission for image reuse outside statutory exceptions. No general
reuse licence was identified for event text. Cite the gallery and event URL.
No images are retrieved.

See [source notes](references/source-notes.md) for parsing details.
`scripts/provenance.py` provides JSON envelopes. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for one live request.

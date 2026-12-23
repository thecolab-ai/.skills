---
name: sydney-opera-house
description: "Check Sydney Opera House What's On for a Sydney, Australia date. Returns show titles, venues, categories, advertised date labels and links. Excludes performance times, tickets and availability."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.category: "events-and-media"
  thecolab.source_owner: "Sydney Opera House"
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
  thecolab.source_url: "https://www.sydneyoperahouse.com/whats-on"
  thecolab.allowed_domains: "www.sydneyoperahouse.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sydney Opera House What's On

Run from the skill folder. The default is today in Sydney. Use `--date`
with a local YYYY-MM-DD for a future day.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --json
```

- Report the Sydney calendar date (Australia/Sydney, AEST or AEDT), listing
  count and UTC retrieval time. The calendar has no update timestamp.
- Preserve the advertised date labels, including ranges and nonconsecutive
  days. A date-filtered listing can cover a whole season. Performance times,
  changes, availability and cancellations are unknown. Link to the event.
- A missing category is unknown. A date with no returned listings gives
  an error and does not establish that the venue is closed. No archive.
  Up to five calendar pages are read. Incomplete paging gives an error.

© Sydney Opera House. [Website terms](https://www.sydneyoperahouse.com/terms-conditions/website-terms-use)
limit material to personal, non-commercial use. No republication permission
is implied. See [source notes](references/source-notes.md).

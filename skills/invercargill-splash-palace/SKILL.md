---
name: invercargill-splash-palace
description: "Check Splash Palace pool, hydroslide, waves, learners pool and café hours in Invercargill, New Zealand. Returns regular timetables, dated holiday hours, notices, address, phone and parking information. No live open status or lane availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "southland"
  thecolab.place: "invercargill"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Invercargill City Council"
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
  thecolab.source_url: "https://www.splashpalace.co.nz/02-visit/opening-hours"
  thecolab.allowed_domains: "www.splashpalace.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Splash Palace opening hours

Use the [Invercargill opening hours page](https://www.splashpalace.co.nz/02-visit/opening-hours).
The site refused a cloud server during verification. Use a home connection
if blocked. Allow at least seven seconds between queries.

```bash
python3 skills/invercargill-splash-palace/scripts/cli.py --json
```

- Start with `meta.dated_hours` and `meta.notices`. Keep past dates separate.
  `past` compares the last calendar day of a row with the local date.
  An empty list or a past notice cannot rule out other changes.
  The publication time on a notice belongs only to that notice.
- If `meta.partial` is true, quote `skipped_count` and `skipped`. Leave
  skipped periods unknown, especially where holiday hours could apply.
  `meta.visit` contains the published address, phone and parking note when available.
- Read the main facility and relevant amenity rows together. Preserve
  separate weekday, weekend, school holiday and public holiday labels.
  The leisure pool's `waves_and_sprays` times apply only to those features.
  Some amenity hours extend beyond the main schedule or overlap special
  dates. Quote both and leave actual access unknown in such cases.
- Quote the source URL and UTC retrieval time. All schedule dates and times
  are local to Invercargill (Pacific/Auckland). The regular timetable is
  undated. `total` counts recurring schedules on this single page.
  No lane counts, current open status or inferred school holiday dates.
- Exit 2 means invalid input, 4 blocked or rate limited, 5 network failure,
  6 changed or unverifiable timetable.

© Splash Palace. The [terms](https://www.splashpalace.co.nz/terms-conditions)
describe facility use and membership conditions. No open licence for the
timetable was identified. Check permission for reuse.
See [source notes](references/source-notes.md).

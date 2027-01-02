---
name: auckland-live
description: "Look up Auckland Live shows in New Zealand by URL name. Check advertised dates, venues, NZD price ranges and published performance times for The Civic, Auckland Town Hall, Aotea Centre and more. Includes past shows. No seat availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Auckland Live"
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
  thecolab.source_url: "https://www.aucklandlive.co.nz/"
  thecolab.allowed_domains: "www.aucklandlive.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Live shows

Run from the skill folder. Search with part of the show URL name, including
past listings. Spaces become hyphens. Copy an exact `slug` into `--show`.

```bash
python3 scripts/cli.py --search "Cirque Empire"
python3 scripts/cli.py --show cirque-empire
python3 scripts/cli.py --show trophy-boys --json
```

- Search checks every `/show/` URL in the [sitemap](https://www.aucklandlive.co.nz/sitemap.xml).
  URL names can differ from titles. They have no show dates or update dates.
  A match alone says nothing about whether a production is running.
- Report the advertised date label (`latest_data`), venue, show-level price
  label in NZD, source URL and UTC retrieval time. Keep any past-event label.
  Fees, seats and current availability are unknown.
- List only published structured start times with their Auckland UTC offsets
  (Pacific/Auckland) and status. Status applies to the event, not ticket stock.
  A null list means times unknown. The website may show extra sessions,
  changes or cancellation notices outside its structured listings. Quote
  the partial coverage warning. No performance has been independently confirmed.

Auckland Live retains copyright. Its [terms](https://www.aucklandlive.co.nz/terms-and-conditions)
describe privacy and conditions of entry. No open licence is stated.
The [robots file](https://www.aucklandlive.co.nz/robots.txt) disallows
`/search/events`. This skill uses only the sitemap and show pages.

See `references/source-notes.md` for assumptions, `scripts/provenance.py` for the
JSON envelope, `scripts/test_contract.py` for offline tests and
`scripts/smoke_test.py` for live checks.

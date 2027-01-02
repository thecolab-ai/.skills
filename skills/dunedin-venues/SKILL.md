---
name: dunedin-venues
description: "Check what’s on at Dunedin venues in Otago, New Zealand, including concerts at Dunedin Centre, rugby at Forsyth Barr Stadium and cricket at University of Otago Oval. Look up dates, listed times and event status by venue or day. Covers the Dunedin Venues calendar only. No ticket availability or sales."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "dunedin"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Dunedin Venues Management Limited"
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
  thecolab.source_url: "https://dunedinvenues.co.nz/events"
  thecolab.allowed_domains: "dunedinvenues.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dunedin Venues calendar

For private, non-commercial use only. [Dunedin Venues' terms](https://dunedinvenues.co.nz/terms-of-use)
prohibit downloading, modifying, transmitting or otherwise using website
material for public or commercial purposes. The MIT licence covers code.

Use `scripts/cli.py` for the [What's On calendar](https://dunedinvenues.co.nz/events).
No key or account is required.

```bash
python3 skills/dunedin-venues/scripts/cli.py events --json
python3 skills/dunedin-venues/scripts/cli.py events --venue "Forsyth Barr Stadium"
python3 skills/dunedin-venues/scripts/cli.py events --date 2027-02-20 --json
```

- Use `meta.venues` for available venue codes. Spaces can replace hyphens.
  An unlisted venue or past date is an input error. Combine both filters
  to narrow the results. An empty date search means no matching date is listed.
- Each published date gets one row. Local dates and times use Pacific/Auckland
  (NZST or NZDT). A null time is unknown. A date alone cannot tell you when
  doors open. The calendar can still include past dates, marked `date_passed`.
- Keep the venue, date and source `event_status` together. Link to `event_url`.
  Even an active listing cannot establish ticket availability. No booking,
  pricing or live cancellation checks are performed.
- `meta.total_events` and `total_sessions` cover the single published calendar,
  `matched_sessions` counts returned rows. `complete` applies only to this page.
  Retrieval time is UTC. The calendar gives no overall update timestamp.

See [source notes](references/source-notes.md) for coverage and failure cases.
`scripts/provenance.py` builds JSON replies. Run `scripts/test_contract.py` offline
and `scripts/smoke_test.py` for one live check.

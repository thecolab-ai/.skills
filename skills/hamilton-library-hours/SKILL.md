---
name: hamilton-library-hours
description: "Check Hamilton City Libraries branch addresses and posted hours in New Zealand. Find Hillcrest at Hamilton Gardens, Rototuna and other locations, weekday panels, closures and the Christmas and New Year notice. Excludes real-time opening status, library catalogues, events and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.place: "hamilton"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Hamilton City Libraries"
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
  thecolab.source_url: "https://hamiltonlibraries.co.nz/location-and-hours"
  thecolab.allowed_domains: "hamiltonlibraries.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---
# Hamilton City Libraries locations and hours

Run from the skill folder. No login or cache.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --branch Hillcrest --json
```

With no filter, list [locations](https://hamiltonlibraries.co.nz/location-and-hours)
and network alerts. Add `--branch` to fetch hours for each name or
alternate name containing the search text, ignoring case and macrons.
Use `--json` with either command.

- Preserve the full heading, address and branch URL for every match.
  Hillcrest at Hamilton Gardens and the Masters Avenue site are separate.
  Keep closure wording even when the branch has a weekday panel.
- Read the panel alongside dated branch notices and site alerts in
  Pacific/Auckland time. The weekday panel can mix ordinary hours and
  holiday closures. It has no week dates. Avoid assigning the panel to
  today, promising access or inferring regular hours.
- When the Christmas and New Year banner is active, include the relevant
  lines from its linked notice. Preserve missing years and report any
  conflicting dates or hours. For example, the site has displayed
  “Monday 28 December 2027” even though that date falls on Tuesday.
  Leave the intended date unknown.
- Report matches out of directory entries, skipped items, warnings,
  page URLs and UTC retrieval time. The sitemap dates for the directory
  (`latest_data`), branches and notice (`page_modified`) indicate page
  changes only. Missing dates are unknown. `partial` includes date
  warnings even when no rows were skipped.

© Hamilton City Libraries. No open licence or commercial reuse grant
was found in the [library policies](https://hamiltonlibraries.co.nz/about/library-policies-and-guidelines).
MIT covers code only. See [source notes](references/source-notes.md).

Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
JSON uses `scripts/provenance.py`.

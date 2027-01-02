---
name: tas-parks-alerts
description: "Search Tasmania, Australia park and reserve alerts for track closures, campground restrictions, fires, events and works. Returns notice wording, affected places and review dates. No real-time emergency status, access guarantee or safety advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Tasmania Parks and Wildlife Service"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://parks.tas.gov.au/explore-our-parks/know-before-you-go/alerts"
  thecolab.allowed_domains: "parks.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tasmania park alerts

```bash
python3 skills/tas-parks-alerts/scripts/cli.py --json
python3 skills/tas-parks-alerts/scripts/cli.py --search "Mt King William"
python3 skills/tas-parks-alerts/scripts/cli.py --search "Three Capes" --json
```

- Start with all published notices. `--search` matches a case-insensitive
  substring of the category, title, affected locations or notice body.
  A track can be covered by an area-wide notice without being named.
  An unmatched query fails and says nothing about whether a place is open.
- Cite [Tasmania Parks and Wildlife Service](https://parks.tas.gov.au/explore-our-parks/know-before-you-go/alerts).
  Quote effective dates, review time and qualifications from the message.
  The list can include future works and old notices. Null `until` means
  no end date in the heading. The body may contain other dates.
  This page cannot confirm real-time access, safety or emergency status.
- Treat review times as Tasmania local time (Australia/Hobart, AEST or
  AEDT). The publisher does not print an offset. Retrieval is UTC.
- [Tasmanian Government copyright](https://www.tas.gov.au/codi) permits
  non-commercial downloading, printing and reproduction with attribution
  to the copyright owner and source location. Other uses require permission
  unless expressly licensed. See [source notes](references/source-notes.md).

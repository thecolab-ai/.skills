---
name: auckland-maritime-museum
description: "Check New Zealand Maritime Museum entry and heritage sailing prices in Auckland, resident proof, family pass limits, normal hours and final entry. No booking, live sailing departures or temporary closures."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "New Zealand Maritime Museum"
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
  thecolab.source_url: "https://www.maritimemuseum.co.nz/visit/admission"
  thecolab.allowed_domains: "www.maritimemuseum.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland maritime museum entry and heritage sailing prices

Use from this folder with Python 3.10+ and network access. The
[museum terms](https://www.maritimemuseum.co.nz/terms-and-conditions)
require express written permission to use site material, including text
and images. Check permission before use. MIT applies to the code only.

```bash
python3 scripts/cli.py --audience resident --ticket sailing
python3 scripts/cli.py --audience visitor --ticket entry --json
python3 scripts/cli.py --json
```

Read one [admission page](https://www.maritimemuseum.co.nz/visit/admission).
Choose Auckland resident or visitor and museum entry or heritage sailing.
Omit either filter to include both. The page total counts price entries
before filters. If partial, report skipped rows and treat their fares
and the total as unknown.

Quote NZD prices with the exact passenger category, address or concession
proof, child ages and any family composition and vessel exclusions.
Use `proof_details` for the museum's examples. The group minimum in
`admission_prebooking_min_group` concerns advance admission bookings only.
A null value means unknown. Heritage sailing rates include museum entry.
A supervising adult must accompany
all children at all times. Other vessel conditions may apply. No reservations, individual eligibility
decisions or availability checks.

Give regular hours, last entry and the stated exception in Pacific/Auckland
local time. No live open or closed status. Cite the museum, source URL and
UTC retrieval time. Rate dates and temporary changes are unknown.

See [source notes](references/source-notes.md). `scripts/provenance.py`
supplies metadata. `scripts/test_contract.py` checks fixtures offline and
`scripts/smoke_test.py` checks the unfiltered page live.

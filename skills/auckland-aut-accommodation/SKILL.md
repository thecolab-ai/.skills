---
name: auckland-aut-accommodation
description: "Look up Auckland University of Technology (AUT) student accommodation fees in New Zealand. Read room agreement dates, weekly rates, totals and other fees at City or North Campus. No availability, payment schedule or booking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "education"
  thecolab.source_owner: "Auckland University of Technology"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.aut.ac.nz/student-life/accommodation/fees-for-aut-student-accommodation"
  thecolab.allowed_domains: "www.aut.ac.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# AUT student accommodation fees

Use the [AUT fees page](https://www.aut.ac.nz/student-life/accommodation/fees-for-aut-student-accommodation)
to look up published agreement dates and costs for Te Āhuru Mayoral Drive
(City) or Akoranga Student Village (North). Run from this directory.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --campus north --json
```

Omit `--campus` for both or use `city` or `north`. Return the campus,
fee year, restrictions, agreement length, NZD weekly rate and room total.
Preserve separate semester dates as printed (Pacific/Auckland). Always
include applicable other fees and their notes. A semester-only charge
may be separate. Optional and variable charges without figures are unknown.
Do not add charges, quote an all-inclusive total or infer eligibility.

Include the link, page modification and UTC retrieval times, row counts,
warnings and any skipped rows or tables. A partial response cannot establish
the absence of another fee. Summer rates, instalment schedules, deposits,
availability, bookings and payments are outside scope.

This site refuses some cloud servers. Run it from a home connection.
Invalid options exit 2, blocked access 4, network failures 5 and
unverifiable data 6. Observe any retry delay.

[AUT copyright](https://www.aut.ac.nz/copyright) allows fair dealing
with university-owned material for private research and study. Seek
permission for other uses. Third-party rights are separate. See
[source notes](references/source-notes.md).

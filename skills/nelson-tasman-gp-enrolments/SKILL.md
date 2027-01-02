---
name: nelson-tasman-gp-enrolments
description: "Check Nelson and Tasman GP enrolment notices, restrictions, practice phone numbers and listed fees by age band and Community Services Card in New Zealand. No eligibility decisions, appointment availability, enrolment or medical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "nelson,tasman"
  thecolab.category: "health"
  thecolab.source_owner: "Nelson Bays Primary Health"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://www.nbph.org.nz/services/find-a-gp"
  thecolab.allowed_domains: "www.nbph.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Nelson and Tasman general practices

Read Nelson Bays Primary Health's [directory](https://www.nbph.org.nz/services/find-a-gp)
and both [fees tables](https://www.nbph.org.nz/services/gp-fees-table).
Run from this skill directory.

```bash
python3 scripts/cli.py --search Rata
python3 scripts/cli.py --enrolment closed --json
python3 scripts/cli.py --search Mapua
```

Search by part of an address or practice name, ignoring case and macrons.
Optionally filter by the published new patient indicator. Use `phone` for the
practice's listed number when available. It does not confirm availability.

- `welcome` means New Patients Welcome, `limited` means Limited
  Enrolments and `closed` means Not Currently Enrolling. These describe
  enrolment only. Keep any published restriction with the label.
- `unknown` indicates conflicting markers. Missing conditions are
  unknown. Never infer eligibility, acceptance or appointment availability.
- With no filters, show all matched practices on the two unpaged sources.
  Report the provider, both links and UTC retrieval time. Both pages are
  undated and can be stale. If `meta.partial`, give `skipped_count` and
  `skipped`. Omitted practices have unverified details.
- Keep the age range in years and NZD price label with the Community
  Services Card (CSC) category. The tables do not specify every visit
  type or extra charge. No quote, medical advice, booking or enrolment.

Copyright © [Nelson Bays Primary Health](https://www.nbph.org.nz/services/find-a-gp).
The directory footer identifies copyright ownership. No open licence
or commercial reuse permission identified. See [source notes](references/source-notes.md).

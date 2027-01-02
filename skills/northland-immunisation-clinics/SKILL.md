---
name: northland-immunisation-clinics
description: "Look up Northland, New Zealand community immunisation clinic schedules by area or venue. Returns published vaccination hours, mobile stops and drop-in or booking notes. No live opening, vaccine availability, bookings or medical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.category: "health"
  thecolab.source_owner: "Health New Zealand | Te Whatu Ora"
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
  thecolab.source_url: "https://www.healthnz.govt.nz/hospitals-services/hospitals/northland/community-clinics/community-immunisation-clinics-northland"
  thecolab.allowed_domains: "www.healthnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northland community immunisation schedules

Read Health NZ's [Northland schedules](https://www.healthnz.govt.nz/hospitals-services/hospitals/northland/community-clinics/community-immunisation-clinics-northland).
[robots.txt](https://www.healthnz.govt.nz/robots.txt) disallows automated access to this path.
Check that your use is allowed. Run from this skill folder.

```bash
python3 scripts/cli.py --search Kaikohe
python3 scripts/cli.py --search Kaitaia --json
python3 scripts/cli.py --search Whangarei
```

Search matches any part of the area heading or schedule text, ignoring
case and macrons. Omit the filter for the whole page. Counts refer to
area sections. Results include all clinics in each matching section.

- Read lines in published order. Keep venue, recurrence, time (local
  NZST/NZDT), exceptions, age or enrolment wording and booking notes
  together. Email links are omitted. External links are never followed.
- Report source warnings, page update date and UTC retrieval time.
  Clinics are subject to change. Some sections only link to schedules.
  The Kaikohe section has called an event one-off while listing weekly
  hours. Preserve both statements and mark recurrence unknown.
- Never compute a next date, assume holiday opening or infer eligibility,
  vaccine supply or availability. No medical advice or booking actions.
- Credit © Health New Zealand | Te Whatu Ora or the Crown. Indicate
  filtering and formatting. [Copyright terms](https://www.healthnz.govt.nz/copyright)
  specify [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except
  photos, illustrations, logos and identified third-party works.

See [source notes](references/source-notes.md).

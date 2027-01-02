---
name: nz-first-aid-courses
description: "Find New Zealand Red Cross first aid courses by region, with dates, local start and end times, venues, duration and advertised fee in NZD. No bookings, space availability or medical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "New Zealand Red Cross"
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
  thecolab.source_url: "https://first-aid.redcross.org.nz/book-course/"
  thecolab.allowed_domains: "first-aid.redcross.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Red Cross first aid courses

From the skill folder, list the current region and course codes. Copy one
of each exactly, preserving capitals and doubled hyphens.

```bash
python3 scripts/cli.py --options
python3 scripts/cli.py --region WellingtonRegion --course comprehensive-first-aid
python3 scripts/cli.py --region AucklandRegion --course essential-first-aid --json
```

- Report the course, region, venue and address. Keep the start and end
  dates with their local times and offsets. These use mainland NZ time
  (Pacific/Auckland). Multi-day rows give the outer times only.
- Quote the displayed NZD cost and duration separately. Hybrid training
  can also require online study. The timetable cannot establish eligibility,
  qualifications, total study time or the final amount payable.
- Report the number listed, [source](https://first-aid.redcross.org.nz/book-course/)
  and UTC retrieval time. Flag past start dates. The single page includes
  collapsed dates. Further dates, changes and spaces are unknown.
  Never follow booking links.
- All commands accept `--json`. A course with no dates in that region
  exits 6, because the page's notice does not name the region. Report the dates as unknown. An unknown code exits 2. On a server error, report the timetable as unknown.
  A home connection may work when a cloud server fails.

Credit New Zealand Red Cross. Its [Code of Practice](https://www.redcross.org.nz/first-aid/about-first-aid/why-learn-with-us/code-of-practice)
reserves training materials and course content for NZRC purposes unless
permission is granted. No open licence for timetable reuse was found.
Check permission before republication or commercial use.

See [source notes](references/source-notes.md).

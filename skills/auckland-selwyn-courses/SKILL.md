---
name: auckland-selwyn-courses
description: "Browse Selwyn Community Education's upcoming short courses, night classes and weekend workshops in Auckland, New Zealand by category and page. Returns advertised fees, venue and dates. No booking, subsidy decisions or live availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "education"
  thecolab.source_owner: "Selwyn Community Education"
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
  thecolab.source_url: "https://www.selwyncomed.school.nz/upcoming-courses/"
  thecolab.allowed_domains: "www.selwyncomed.school.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Selwyn Community Education, Auckland

Read the [upcoming course listings](https://www.selwyncomed.school.nz/upcoming-courses/).
Run from this skill directory.

```bash
python3 scripts/cli.py --categories
python3 scripts/cli.py --category 201-spanish
python3 scripts/cli.py --category 8-cooking --page 2 --json
```

Use a live category code. Omit the category to browse all topics.
Each call reads one page. Report its number, page count and returned
count. Follow next_page while present. Never imply earlier pages
were read. The total is unknown for multi-page lists. Categories can
overlap and a course may run more than once.
If `meta.partial` is true, report `skipped_count` and the titles in
`skipped`. A single-page total includes skipped listings. The
`paging_complete` flag only describes page coverage.
When Selwyn says “No events to show” on page 1, the result is empty
with a total of zero and no latest_data. Pages beyond the end and
unknown categories return exit code 2.

- Cite Selwyn, the link and UTC retrieval time. The update date is
  unknown. For courses latest_data is the latest returned start on
  this page. Times are local to Auckland (NZST/NZDT). The range spans first
  start to final end. Keep the published schedule and flag past courses.
  If the schedule and structured event times disagree, show both and
  flag the time as uncertain.
- Quote only the advertised NZD fee including GST. A missing fee means
  unknown. Exclude assumptions about places, enrolment, refunds, extra
  costs or subsidy eligibility. No bookings.
- The [terms](https://www.selwyncomed.school.nz/terms-and-conditions/)
  cover enrolment, refunds, transfers and subsidies. Subsidised fees
  have eligibility, evidence and attendance conditions. No express
  open data licence found. Link to the course for details.

See [source notes](references/source-notes.md).

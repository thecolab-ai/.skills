---
name: nz-sign-language-classes
description: "Find New Zealand Sign Language (NZSL) classes and Deaf culture workshops on TeachSign, with published dates, times, sessions, tuition type, category and listed cost. No enrolment, seat checks, tutor contacts or teaching materials."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "New Zealand Sign Language Teachers Association"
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
  thecolab.source_url: "https://www.teachsign.org.nz/learners/nzsl-class-listings"
  thecolab.allowed_domains: "www.teachsign.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand Sign Language classes

Search the [TeachSign directory](https://www.teachsign.org.nz/learners/nzsl-class-listings).
Run from this skill folder.

```bash
python3 scripts/cli.py --search "Level 1C"
python3 scripts/cli.py --search Cambridge --json
```

Search across title, area, venue, category, tuition type, dates,
times and selected overview facts. Omit the filter for all listings.
Search ignores case, macrons, quotes and dash styles. `--search Monday`
finds weekday mentions in dates and overview time ranges. `--search beginner`
includes “Beg” titles and beginner mentions, including follow-on courses.
Neither establishes session dates or prerequisites.
Reads all directory pages in order, up to 60 listings. A larger
or incomplete directory returns an error.

- Keep dates, time wording, venue, tuition type, sessions, listed
  cost and warnings together. Similar listings can be separate classes.
  Include `overview_facts` and flag conflicting dates, weekdays or times.
  Never infer weekly dates from endpoints or session counts.
- Assume NZ local times (NZST/NZDT) and NZD for dollar amounts unless
  indicated. The source does not confirm zone, currency or page update.
  Undated classes and midnight placeholders need confirmation.
  Missing cost means unknown. Never infer free entry or open seats.
- Report source page, counts and UTC retrieval time. No bookings,
  tutor contacts, registration links, class resources or posters.

© New Zealand Sign Language Teachers Association. The [terms](https://www.teachsign.org.nz/about-teachsign/terms-of-use/)
limit teaching materials to eligible NZSLTA members for personal or
classroom use. No sharing with ineligible people or copying, printing
or distributing materials for profit. Contact TeachSign for permission.
Use public directory facts only. See [source notes](references/source-notes.md).

An explicit zero count on the first page with no cards, paging or error
messages returns an empty list. Check `meta.skipped_count` and `meta.skipped` for unreadable
cards. Unverified directories and misses with skipped cards exit 6.
A filter miss on a fully read populated list exits 2.

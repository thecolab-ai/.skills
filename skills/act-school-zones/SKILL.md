---
name: act-school-zones
description: "Find Australian Capital Territory public school zones by Canberra suburb. Returns published Priority Enrolment Area schools, address splits, shared zones and year-level notes. No street geocoding or decision about placement."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.place: "canberra"
  thecolab.category: "education"
  thecolab.source_owner: "ACT Government"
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
  thecolab.source_url: "https://www.act.gov.au/education-and-training/find-a-school-and-enrol/find-a-school-in-your-priority-enrolment-area"
  thecolab.allowed_domains: "www.act.gov.au,creativecommons.org"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT public school zones

Look up one suburb in the [ACT Government Priority Enrolment Area table](https://www.act.gov.au/education-and-training/find-a-school-and-enrol/find-a-school-in-your-priority-enrolment-area). Use the full name. All spellings that match after ignoring accents, case, quotes and dash spacing are returned. Leave at least 20 seconds between requests to this site.

```bash
python3 scripts/cli.py Whitlam
python3 scripts/cli.py Jacka --json
```

Read `school_details` in order. Preserve school years, streets, shared zones and year levels, including older wording in the same row. Keep `area_notes` and `changes_mentioning_suburb` with it. These notices match the suburb name anywhere, including in school names. Check their context before attributing changes. No match in those notices cannot rule out other changes.

Report the two school years in the heading, page update date and UTC retrieval time. Canberra uses Australia/Sydney time including daylight saving. The table cannot assign a street address or guarantee a particular school. Refer to the official page and its map when boundaries or notices are unclear. No applications or non-government schools.

Keep the page’s warning about specialist and early childhood schools with the result. A school listed as an application option may have separate entry criteria.

One page contains the full table. If `complete` is false, report `skipped_count` and `skipped`. These can include unidentified or damaged rows elsewhere in the table. Unknown or blank suburb exits 2, missing time zone 3, blocked or rate limited 4, network failure 5 and an unverifiable result 6.

© Australian Capital Territory. Reformatted text extracts under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [ACT copyright](https://www.act.gov.au/copyright) excludes third-party and separately licensed material, insignia, logos and trademarks unless stated otherwise. Retain attribution and the licence link. No endorsement implied. See [source notes](references/source-notes.md).

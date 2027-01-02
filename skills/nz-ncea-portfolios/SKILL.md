---
name: nz-ncea-portfolios
description: "Look up NZQA's final 2027 dates for New Zealand schools to submit NCEA and NZ Scholarship portfolios and reports by subject and level. Excludes students' school deadlines, exam sessions and results."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "New Zealand Qualifications Authority"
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
  thecolab.source_url: "https://www2.nzqa.govt.nz/ncea/exam-timetable-and-key-assessment-dates/exam-timetable/"
  thecolab.allowed_domains: "www2.nzqa.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZQA portfolio and report deadlines

Read the school submission table on the [NZQA exam timetable](https://www2.nzqa.govt.nz/ncea/exam-timetable-and-key-assessment-dates/exam-timetable/).
Run from this skill directory.

```bash
python3 scripts/cli.py --subject 'Visual Arts'
python3 scripts/cli.py --level 1 --subject Music --json
python3 scripts/cli.py --level scholarship
```

Omit both filters to see all entries. Subject matches part of a name
ignoring case. Level accepts `1`, `2`, `3` or `scholarship`. Results count
subject and level pairs from a single table. No match leaves the date
unknown.

- Report the year, level, NZ local date, NZQA link and UTC retrieval
  time. Flag dates already past. The page has no update date and its
  introduction has referred to 2026. Only the section explicitly headed
  2027 is used. Dates may change.
- These are final dates for schools to submit to NZQA. Student hand-in
  dates and times, exam sessions and the kind of material required
  for an individual standard are unknown.
- Credit © New Zealand Qualifications Authority (NZQA) in writing
  and indicate filtering. See [site terms](https://www2.nzqa.govt.nz/about-this-site/)
  and [copyright](https://www2.nzqa.govt.nz/about-this-site/copyright/).
  NZQA identifies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
  with exceptions. Assessment materials are for reference and citation
  only. Third-party rights apply separately. Apply to NZQA for commercial use.

See [source notes](references/source-notes.md).

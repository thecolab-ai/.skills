---
name: nsw-school-terms
description: "Find New South Wales public school term dates, school holidays and development days in Australia for an Eastern or Western division school year. Covers the standard NSW calendar only. Individual schools and border areas may vary."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "education"
  thecolab.source_owner: "NSW Department of Education"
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
  thecolab.source_url: "https://education.nsw.gov.au/schooling/calendars"
  thecolab.allowed_domains: "education.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW public school calendars

Find the first and last student days, development days and school holidays
for a published school year. The [department's annual pages](https://education.nsw.gov.au/schooling/calendars)
for 2026 and 2027 were verified. The [future calendars](https://education.nsw.gov.au/schooling/calendars/future-and-past-nsw-term-and-vacation-dates)
also list term boundaries and holidays for 2028 to 2030.

Run from the skill folder.

```bash
python3 scripts/cli.py 2027 --json
python3 scripts/cli.py 2026 --division western --json
python3 scripts/cli.py 2028 --division "Western division" --json
```

By default both divisions are included. Filter with `--division eastern` or
`--division western`. The optional word “division”, case, accents, quotes and
dash separators are accepted. Keep the division with every date. The [Western
division schools](https://education.nsw.gov.au/schooling/calendars/late-start-schools)
have a later start. Some schools near the Queensland and Victoria borders
follow different calendars. Local development days may change.

For annual calendars, read `student_terms` for attendance dates. Quote the department's
`source_text` for development days, keeping individual days and ranges
distinct. Ranges can span weekends. Holiday periods include the summers
before and after the school year. Dates are local calendar days in NSW,
with Australia/Sydney used for date checks. No time conversion is needed.

For summary calendars, `published_terms` can include staff days. Empty
`student_terms` and `development_days` mean those dates are unknown.
Only the holiday following each term is listed. Report this partial coverage.

Report the source URL, page update date (`meta.latest_data`) and UTC
retrieval time. Flag a past school year or an update over 365 days old as
stale. Total and returned counts refer to divisions. Missing or conflicting
dates leave that division unknown. Report `skipped_count` and `skipped`
when a division is withheld.

© State of New South Wales (Department of Education), 2023.
[Department copyright](https://education.nsw.gov.au/rights-and-accountability/copyright)
applies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with
exceptions for logos, trade marks and third-party material. Calendar data
has been filtered and reformatted. See [source notes](references/source-notes.md).

Education NSW robots.txt excludes /search, which this lookup does not use.

---
name: nsw-election-dates
description: "Check New South Wales, Australia 2027 state election key dates and published times. Search the official timeline for nominations, early or postal voting, election day, results estimates and disclosure deadlines. No voter eligibility, enrolment or polling place lookup."
license: MIT
compatibility: "Requires Python 3.10+, system time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "government"
  thecolab.source_owner: "NSW Electoral Commission"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://elections.nsw.gov.au/elections/state-elections"
  thecolab.allowed_domains: "elections.nsw.gov.au,creativecommons.org"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW state election key dates

Choose the 2027 NSW State election under [State elections](https://elections.nsw.gov.au/elections/state-elections)
and open “What are the key dates?”. Use the timeline for published dates
and times. Check the Commission page for updates before relying on deadlines.

```bash
python3 skills/nsw-election-dates/scripts/cli.py --contains postal
python3 skills/nsw-election-dates/scripts/cli.py --contains "declaration of results" --json
python3 skills/nsw-election-dates/scripts/cli.py --contains 2027-03-13 --json
python3 skills/nsw-election-dates/scripts/cli.py --json
```

Search event text with a case-insensitive substring, whole words in a date
heading (such as `13 March`), or an ISO date. Results keep all
entries on matching dates. Quote only the relevant entries and keep any
eligibility wording, times and “expected” or “estimated” qualifiers.
Distinguish closing dates for applications from receipt of votes.
Do not infer missing times, eligibility, legal obligations or actual results.

Use the NSW dates and clock times as printed. The timeline gives no explicit
zone. Do not convert to another zone. The calendar uses Australia/Sydney
for date checks, including daylight saving. Report the Commission link, page
update, UTC retrieval time, any warnings and skipped dates. Totals count
date groups. See [source notes](references/source-notes.md).

© State of New South Wales through the NSW Electoral Commission.
[Copyright and linking conditions](https://elections.nsw.gov.au/copyright)
require this notice, a [CC BY 4.0 link](https://creativecommons.org/licenses/by/4.0/)
and identification of changes. Results select dates, normalise spacing and
add ISO dates. Exceptions include marks, images, personal information,
source code and third-party material. Link to the homepage or a high-level
page in a new window. Avoid implying endorsement. The robots policy allows
general access, disallows named crawlers and signals search=yes, ai-train=no
and use=reference. Check that your use is allowed.

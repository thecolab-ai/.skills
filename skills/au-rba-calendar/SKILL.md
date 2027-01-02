---
name: au-rba-calendar
description: "Australian RBA calendar for the next cash rate announcement, Monetary Policy Board meeting dates, media conferences and minutes releases. Scheduled Sydney times only, no rate predictions or past decisions."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Reserve Bank of Australia"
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
  thecolab.source_url: "https://www.rba.gov.au/coming-up/"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Reserve Bank of Australia calendar

Read [Coming Up](https://www.rba.gov.au/coming-up/) with Python 3.10+ and
Sydney zone data from the library root. No authentication or paging.

```bash
python3 skills/au-rba-calendar/scripts/cli.py decision --limit 1
python3 skills/au-rba-calendar/scripts/cli.py minutes --limit 2 --json
python3 skills/au-rba-calendar/scripts/cli.py all --limit 5
```

- Choose `decision` for the announced release time, `meeting` for inclusive
  board dates, `minutes` for publication of the record, `conference` for
  media conferences or `all` for these four kinds. Excludes quarterly
  Statements on Monetary Policy and other boards.
- Quote the schedule as planned, including **Australia/Sydney**. Timed events
  carry the local offset (AEDT +11 or AEST +10). Meetings remain listed
  through their last calendar day if present. No meeting times are inferred.
- Results start with the earliest event. Optional `--limit` takes 1–50.
  `total` counts all listed matches, `returned` counts rows shown and
  `complete` indicates whether all matches were returned. `latest_data`
  is the last scheduled policy event date across kinds. No page update time
  is supplied. Retrieval is UTC. Check again for schedule changes.
- See [source notes](references/source-notes.md) for validation and limits.

Source: RBA 2026. The [RBA copyright notice](https://www.rba.gov.au/copyright/)
provides general material under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
with exceptions including financial data, the cash rate and third-party material.
Credit the RBA with year and link the source. This lookup reformats event
dates. Avoid implying endorsement. Check the separate terms before reusing
financial data or third-party content.

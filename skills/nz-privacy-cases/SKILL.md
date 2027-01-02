---
name: nz-privacy-cases
description: "Browse New Zealand Office of the Privacy Commissioner case notes, tribunal summaries and court decision summaries with dates and source links. Filter titles and excerpts on a selected page. Excludes full judgments, legal advice and archive-wide keyword search."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Office of the Privacy Commissioner"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.privacy.org.nz/resources-and-learning/case-notes-and-court-decisions/"
  thecolab.allowed_domains: "www.privacy.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Privacy Commissioner case notes and summaries

Read one page of the Office's [case notes](https://www.privacy.org.nz/resources-and-learning/case-notes-and-court-decisions/),
[tribunal decisions](https://www.privacy.org.nz/resources-and-learning/tribunal-decisions/)
or [court decisions](https://www.privacy.org.nz/resources-and-learning/court-decisions/).
Run from this skill directory. Allow **10 seconds between requests**
under [robots.txt](https://www.privacy.org.nz/robots.txt).

```bash
python3 scripts/cli.py notes --contains camera --json
python3 scripts/cli.py tribunal --page 2 --json
python3 scripts/cli.py court --contains "Supreme Court"
```

- Pages start at 1. Omit `--contains` to see every card on the requested
  page. Matching is a case-insensitive substring in the title or excerpt.
  It does not search full case texts. No match on a populated page exits 2.
- Always report the page, page count, displayed range and source total.
  `page_count` counts entries on this page and `returned` counts matches.
  `next_page` is null at the end. `partial` is true on all multi-page
  indexes, even the final page. `paging_complete` is true only for an
  index that fits on one page. Check `skipped_count` and `skipped` for unreadable
  cards included in the displayed range. All cards sharing a record link
  on the same page are skipped. Skips also set `partial`. If none
  of the readable cards match and any were skipped, the lookup exits 6.
  Pages can overlap or change between
  requests. Never sum page counts as unique cases.
- Quote the title, link and displayed listing date. Dates have no
  published time zone. `listed` can be unknown (`null`). The case year
  can differ from the listing year. `latest_data` is the newest readable
  date on the page before filtering, omitted if all dates are unknown.
  Index revision time and currency of older summaries are unknown.
- Credit the Office of the Privacy Commissioner, cite the index URL and UTC
  retrieval time. Treat summaries as historical source material. Do not
  infer identities, current law, remedies or legal advice from these cards.

[Copyright and disclaimer](https://www.privacy.org.nz/about-us/copyright-and-disclaimer/)
permit reuse of Office-created material, including commercially, under
[CC BY 3.0 NZ](https://creativecommons.org/licenses/by/3.0/nz/).
Credit the Office and avoid implying endorsement. Third-party material
is excluded. See [source notes](references/source-notes.md).

Only a zero range and total with no cards or pagination confirm an empty index.

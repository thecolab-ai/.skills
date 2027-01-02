---
name: nz-media-council
description: "Look up New Zealand Media Council complaint rulings about news publications, council meeting dates, case numbers, principles and published decision labels. Excludes broadcasting rulings, complaint submission and interpretation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "New Zealand Media Council"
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
  thecolab.source_url: "https://www.mediacouncil.org.nz/rulings/"
  thecolab.allowed_domains: "www.mediacouncil.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand Media Council rulings

Read the public [rulings archive](https://www.mediacouncil.org.nz/rulings/).
Use `show` only when `list` returns a slug for the Council's structured ruling header.

```sh
python3 skills/nz-media-council/scripts/cli.py list --page 0 --json
python3 skills/nz-media-council/scripts/cli.py list --page 1 --json
python3 skills/nz-media-council/scripts/cli.py show medicana-against-radio-new-zealand
```

- Pages start at **0**. Each call reads one page of up to 100 rulings.
  `--query` matches a case number, title or principle substring on that
  page only, ignoring case. No match on one page says nothing about others.
  `page_total` counts unfiltered rows, archive total is unknown. Follow
  `next_page` until null. `paging_complete` means this is the final page.
  Results can shift between calls. If `partial` is true, `skipped` identifies
  unreadable rows included in `page_total` but missing from the results.
- Different rows can share a link. Check that the case number from `show`
  matches the requested case before quoting a decision. A document link
  can have a URL but no slug. A missing link gives null for both fields.
- Preserve the Council's title, anonymity marks, case number including
  leading zeroes, NZ meeting label, link and UTC retrieval time. Meeting
  labels may have only a month or contain typos. No update date is given.
- `show` also accepts `--json`. Report the decision label as published.
  Listed principles and categories are topics. The label alone cannot
  establish which points succeeded. Read the ruling for findings and
  qualifications. Null fields and empty lists mean unknown. Never infer
  an outcome from an absent decision label. Older text-only rulings
  require opening the source. For BSA decisions use nz-broadcasting-decisions.

© [New Zealand Media Council](https://www.mediacouncil.org.nz/). No open
reuse licence found. Keep attribution and link to the original. No complaint
forms or private files. See [source notes](references/source-notes.md).

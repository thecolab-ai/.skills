---
name: au-council-meetings
description: "Find council meeting dates, agendas, attachments and minutes for Orange and Georges River in NSW and Whitehorse in Victoria, Australia. Only the current public listing, no historical archive or document text."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,vic"
  thecolab.category: "government"
  thecolab.source_owner: "Orange, Georges River and Whitehorse councils via InfoCouncil"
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
  thecolab.source_url: "https://orange.infocouncil.biz/"
  thecolab.allowed_domains: "orange.infocouncil.biz,georgesriver.infocouncil.biz,whitehorse.infocouncil.biz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian council meeting papers

Find dates and links to council agendas, minutes and attachments on the
council’s default index. From the skill folder run, for example,

```bash
python3 scripts/cli.py --council orange --meeting Council
python3 scripts/cli.py --council georges-river --meeting 'Planning Panel' --json
python3 scripts/cli.py --council whitehorse
```

- Select [Orange City Council](https://orange.infocouncil.biz/),
  [Georges River Council](https://georgesriver.infocouncil.biz/) or
  [Whitehorse City Council](https://whitehorse.infocouncil.biz/).
  Report `listing_year` even if it is still the previous year. The latest
  listed meeting triggers a warning after 90 days.
  Optional `--month YYYY-MM` filters dates within that listing year. `--meeting` matches
  a case-insensitive substring of the meeting or committee name.
  `and` and `&` match either spelling.
- Report local dates, any time text as printed and the council's links.
  Use Australia/Sydney for both NSW councils and Australia/Melbourne
  for Whitehorse, with daylight saving. Never infer a missing time.
- Give the source URL and UTC retrieval time. The index has no update
  date. `latest_data` is the latest listed meeting date across the index.
  Count matching rows on the single public page. Supplementary papers
  and excluded attachments can have separate rows for the same meeting.
  Check all rows for that date before reporting missing papers.
- This cannot confirm attendance arrangements, whether a meeting went
  ahead, document availability or all future dates. Missing papers
  mean no link was shown. Files are neither opened nor summarised.

No open licence or separate reuse terms were identified on the three
linked InfoCouncil indexes. Credit the relevant council and check
permission before reusing material. See `references/source-notes.md`.

A header-only grid with recognised columns and valid selections returns an empty list with the schedule unknown. Unreadable rows without any valid meeting exit 6.

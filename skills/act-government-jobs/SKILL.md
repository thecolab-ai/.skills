---
name: act-government-jobs
description: "Find ACT Government jobs in Canberra, Australia by advertised title or organisation. Read listed classifications and salary text where stated, position numbers, appointment notes, closing dates and links. Excludes applications and confirmation of availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "jobs"
  thecolab.source_owner: "Australian Capital Territory"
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
  thecolab.source_url: "https://www.jobs.act.gov.au/opportunities/all"
  thecolab.allowed_domains: "www.jobs.act.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT Government vacancies

Read the ACT [All opportunities](https://www.jobs.act.gov.au/opportunities/all)
board. Use only for personal or internal non-commercial purposes under the
[ACT copyright statement](https://www.jobs.act.gov.au/copyright). The ACT
allows downloading, display, printing and copying in unaltered form for
those purposes. Keep source fields unchanged. Other copying, adaptation,
publication, distribution or commercialisation requires permission.

Run from this skill directory. Allow 20 seconds between requests.

```bash
python3 scripts/cli.py --json
```

Add `--title "Project Officer"` for a title substring or
`--organisation "Education"` for an exact advertised organisation.
Filters combine locally and ignore case. Report the title and appointment
type together. Include the board’s `notes` when present. They can qualify
eligibility, duration, hours or pro-rata salary. Keep the classification, AUD salary text where shown and
position number as printed. An omitted salary or pay period is unknown.
The count is adverts. Some cover several positions or registers.

Cite the board, individual link and UTC retrieval time. `latest_data` is the
newest advertised date among verified adverts. `closing_time` is the board's
timestamp, interpreted in Canberra local time (Australia/Sydney, AEST or
AEDT). Some jobs close earlier than 11:59 pm. Check the linked advert for
exceptions. `deadline_passed` compares the listed time to retrieval.
Availability remains unknown.

`total` counts all adverts and `returned` counts verified matches.
Report `meta.skipped` and `meta.skipped_names` when present. See
[source notes](references/source-notes.md) for limitations.

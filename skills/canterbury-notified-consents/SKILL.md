---
name: canterbury-notified-consents
description: "Search Environment Canterbury's New Zealand index of publicly notified resource consents by topic and stage, including submissions, hearings, recent decisions and Environment Court entries. No deadline checks, archive search or legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Environment Canterbury"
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
  thecolab.source_url: "https://www.ecan.govt.nz/do-it-online/resource-consents/notifications-and-submissions"
  thecolab.allowed_domains: "www.ecan.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canterbury notified consents

Read [Environment Canterbury's index](https://www.ecan.govt.nz/do-it-online/resource-consents/notifications-and-submissions)
for publicly notified resource consents. Each matching section has a heading, any explicit notice and a list of linked entries.

```bash
python3 scripts/cli.py --stage open
python3 scripts/cli.py --find Selwyn --json
python3 scripts/cli.py --stage court --json
```

Omit both filters to see all four sections. `--find` matches a substring of the listed description, ignoring case and macrons. It can be combined with `--stage`.

| Stage | What the index covers |
| --- | --- |
| open | Applications listed for submissions or the council's explicit notice when none are listed |
| hearings | Applications being heard, awaiting a hearing or awaiting a decision |
| decisions | Recent notified decisions. The separate archive is linked in `meta.archive_url` |
| court | Appeals or referrals to the Environment Court |

Report the heading, full listing, application link and any notice together.
The index gives no update date. Its categories can lag the individual case pages.
Do not infer deadlines, outcomes, eligibility or current status. An unmatched search leaves other applications unknown.

`meta.total` and `matched` count index listings before and after filtering. Section notices are separate. `paging_complete` covers the one index page. Cite `source_url` and UTC `retrieved_at`. See [source notes](references/source-notes.md).

[Copyright](https://www.ecan.govt.nz/info/copyright) belongs to Environment Canterbury or its licensors. Reproduction, storage and use are for personal, informational and non-commercial purposes only. Other copying or use requires written permission.

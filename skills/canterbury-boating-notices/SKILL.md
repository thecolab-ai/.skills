---
name: canterbury-boating-notices
description: "Look up New Zealand boating notices from the Canterbury Harbourmaster by waterway or activity. Read navigation hazards, events, temporary notice links, approvals and directions. No live navigation status or safety advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.category: "transport"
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
  thecolab.source_url: "https://www.ecan.govt.nz/do-it-online/harbourmasters-office/recreational-boating/events-notices"
  thecolab.allowed_domains: "www.ecan.govt.nz"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canterbury boating notices

Read [events and notices](https://www.ecan.govt.nz/do-it-online/harbourmasters-office/recreational-boating/events-notices) or [hazards](https://www.ecan.govt.nz/do-it-online/harbourmasters-office/hazards-boating-notices-and-events) on the Canterbury Harbourmaster's pages.

```bash
python3 scripts/cli.py events --find "Caroline Bay"
python3 scripts/cli.py events --json
python3 scripts/cli.py hazards --json
```

Search either page with `--find` for part of a title, date label or body, ignoring case, apostrophes, dashes and macrons.
The document lists also match PDF filenames. Identify filename-only matches
using `matched_filename`. The file contents are unknown. A miss means there was no matching text on that page. It cannot establish that a waterway is clear.

- Events include the upcoming section and two document lists for temporary notices and approvals or directions. Documents can be older and have only a title and link. Keep repeated subjects separate as links and versions may differ.
- Hazards include older entries and associated links. The council says the list is not exhaustive. Links include standalone inline images and the full-size targets of linked thumbnails. Images and documents are not read.
- Quote date labels, text, units and any `uncertainty` together. Times are as printed in the New Zealand context (Pacific/Auckland). Do not fill in missing years or correct times. Never infer permission, safety, closure or current applicability.

Cite `meta.source_url` and UTC `retrieved_at`. The page edit date in `latest_data` is separate from listing dates and can be older. `total` and `matched` count listings before and after the filter. `paging_complete` covers the one selected HTML page. See [source notes](references/source-notes.md).

[Copyright](https://www.ecan.govt.nz/info/copyright) belongs to Environment Canterbury or its licensors. Reproduction, storage and use are for personal, informational and non-commercial purposes only. Other copying or use requires written permission.

Report warnings about missing dates or text even for other listings.
A missing date is null. The page total includes skipped listings. Give
`meta.skipped_count` and `meta.skipped` when present.

Environment Canterbury robots.txt excludes /search, which this lookup avoids.

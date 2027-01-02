---
name: gisborne-facility-closures
description: "Check Gisborne District Council's New Zealand facility, track, park and sports field closure notices by name, with reasons, updates and review dates. No road closures, live access or reopening predictions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "gisborne"
  thecolab.place: "gisborne"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Gisborne District Council"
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
  thecolab.source_url: "https://www.gdc.govt.nz/recreation/facility-closures"
  thecolab.allowed_domains: "www.gdc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gisborne facility closure notices

Read [Gisborne District Council's facility closures](https://www.gdc.govt.nz/recreation/facility-closures) across Tairāwhiti.
Use for council facilities, parks, tracks or sports grounds. Road closures and club cancellations are outside the table.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --facility Makorori --json
```

Omit `--facility` for all notices. It searches part of the facility name, ignoring case and macrons. Notices change. An example can stop matching when a notice is removed. A miss or an empty table leaves access unknown and returns a nonzero exit.

Report `published_status` with the field number if supplied, notes, update time and review time.
**A review date does not mean reopening.** `review_due_or_past` only compares the listed review time with the local clock. A missing review gives null. Keep older notices qualified and never infer current access, safety or that an unlisted facility is open.

Times are read as Pacific/Auckland wall time. Cite `meta.source_url`, UTC `retrieved_at` and the individual notice's update. `latest_data` is the newest row update across the full table. `total` counts notices before filtering, `matched` after. See [source notes](references/source-notes.md).

[Council terms](https://www.gdc.govt.nz/terms-and-conditions) allow non-commercial personal or internal business use. Commercial exploitation and resale are prohibited. Reproduce accurately, avoid derogatory or misleading use and acknowledge the source and copyright of Gisborne District Council. Marks are excluded.

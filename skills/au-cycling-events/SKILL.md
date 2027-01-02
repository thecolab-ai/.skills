---
name: au-cycling-events
description: "Look up upcoming AusCycling calendar events by state, discipline, event type, level and page. Returns titles, descriptions, printed dates and ranges, discipline and state labels, including track, road, BMX, mountain bike and gravel. Excludes results, entry availability and registration."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz,au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "AusCycling"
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
  thecolab.source_url: "https://auscycling.org.au/events"
  thecolab.allowed_domains: "auscycling.org.au,admin.platform.auscycling.org.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# AusCycling upcoming events

Run from the skill folder. Each lookup reads one page of the public
[Events calendar](https://auscycling.org.au/events). Omit filters for all
states and disciplines. Use the same filters when requesting the next page.

~~~bash
python3 scripts/cli.py --state tas --discipline road
python3 scripts/cli.py --discipline track --page 2 --json
python3 scripts/cli.py --state Victoria --discipline Track --level Junior --json
python3 scripts/cli.py --type "Come and Try"
~~~

- `--state` accepts act, nat, nsw, nt, qld, sa, tas, vic, wa, nz or the
  full label. National and New Zealand are calendar tags. Tags may differ
  from the venue or event title.
- `--discipline` accepts road, mountain-bike, track, bmx-racing, gravel,
  cyclo-cross, bmx-freestyle, esports or para-cycling. Keep all labels.
- `--level` accepts junior, masters, elite or para. Use `--type` for
  calendar categories such as Schools, State Championships or Come and
  Try. See `--help` for all choices. Printed labels or hyphenated values
  work. Type and level are page filters. The optional `description` is
  the calendar card's summary.
- Report `page`, `pages`, `returned` and `page_total`. Multi-page totals
  are unknown. `paging_complete` means no next page. It does not imply
  earlier pages were fetched. Follow `next_page` until null for a full
  search. Pages may shift between requests.
- Give the source URL and UTC retrieval time. Report the printed date
  label and any warnings. These are calendar dates without times or a
  stated time zone. The past-date check uses AWST (UTC+08:00). The
  publication date and refresh schedule are unknown. Do not infer that
  an event is confirmed, open for entry or still going ahead.
- Include partial warnings and any skipped positions. Conflicting ranges
  have unknown ISO dates. An event URL is included only for recognised
  AusCycling event links. No third-party pages are fetched.
- A verified empty first page exits 0. Pages past the end or invalid input exit 2, blocked access 4, network failure
  5 and changed or unverified listings 6.

© AusCycling or third parties. Use only for personal, non-commercial
lookups. The [terms of use, section 2](https://admin.platform.auscycling.org.au/uploads/terms-of-use-statement-v1-2020.pdf)
require express written permission for commercial use and prohibit
redistribution or publication. The [copyright statement](https://auscycling.org.au/copyright-statement)
describes limited use of unaltered material. MIT covers the code.
See [source notes](references/source-notes.md).

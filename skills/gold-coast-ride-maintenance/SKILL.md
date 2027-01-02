---
name: gold-coast-ride-maintenance
description: "Check today's Gold Coast, Queensland, Australia ride maintenance schedule at Movie World, Sea World or Wet’n’Wild for closure reasons or a named attraction. No live operating guarantees, future dates, queues, park hours or tickets."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "gold-coast"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Village Roadshow Theme Parks"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://movieworld.com.au/park-info/maintenance-schedule"
  thecolab.allowed_domains: "movieworld.com.au,seaworld.com.au,wetnwild.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gold Coast ride maintenance today

Check `meta.today_confirmed` before reporting today's Queensland schedule
(AEST, UTC+10). The park may still show yesterday's schedule.
Before 10 am the CLI returns it with `today_confirmed` and `complete` both false.
From 10 am a previous-day schedule produces a date error. Say today's schedule is
unknown. Attribute any counts or ride markers only to `meta.latest_data`,
the date selected on the page.
The parks publish one combined count of maintenance notices that may include
weather closures. Preserve each notice's reason and any additional `maintenance_message`. Include the names and count of skipped records from `meta.skipped` and `meta.skipped_count`. A partial list cannot rule out other notices.

```bash
python3 skills/gold-coast-ride-maintenance/scripts/cli.py movieworld
python3 skills/gold-coast-ride-maintenance/scripts/cli.py seaworld --ride Trident --json
python3 skills/gold-coast-ride-maintenance/scripts/cli.py wetnwild --json
```

Without a filter, report the park's counts and flagged attractions. With
`--ride`, match a substring ignoring case, accents, quotes and differences in dash punctuation and report only matching markers
alongside park totals. No match is an error. A green tick describes the
maintenance schedule. **Actual operation is unknown**, including on public
holidays, outside park hours or during changes in weather. No wait times,
later dates, entry information or ticket transactions.

Include the link, schedule date and UTC retrieval time. No update time is
published. If the date is stale or counts disagree, refer to the
[official schedules](references/source-notes.md).

© Village Roadshow Theme Parks. The [website terms](https://themeparks.com.au/terms-and-conditions)
restrict copying to complete, unaltered material for personal, non-commercial
use with copyright and trademark notices intact, subject to the stated
exceptions. Do not imply association. Use only necessary schedule facts
within your permissions. No redistribution of site content.

All three parks’ robots.txt files exclude /api/ and allow the public maintenance pages.

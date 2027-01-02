---
name: nz-aviation-notification-statistics
description: "Get the number of aviation accidents and incidents notified to New Zealand's Transport Accident Investigation Commission (TAIC) each financial year, with active inquiries and reports published, from its annual reports. Rail and maritime are available too. Covers 2016/17 to the newest report. Use for \"how many aviation incidents were notified to TAIC last year\", \"how many TAIC investigations are active\" or a year-by-year trend. Does not count every incident reported to the Civil Aviation Authority, and has no deaths, injuries, airlines or monthly figures."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport Accident Investigation Commission"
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
  thecolab.source_url: "https://taic.org.nz/publications?field_publication_type=6"
  thecolab.allowed_domains: "taic.org.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Aviation notification statistics

```bash
python3 skills/nz-aviation-notification-statistics/scripts/cli.py year
python3 skills/nz-aviation-notification-statistics/scripts/cli.py year 2024/25 --mode all
python3 skills/nz-aviation-notification-statistics/scripts/cli.py trend
python3 skills/nz-aviation-notification-statistics/scripts/cli.py trend --from 2016/17 --json
python3 skills/nz-aviation-notification-statistics/scripts/cli.py reports
```

- A year such as 2025/26 runs from 1 July 2025 to 30 June 2026. Name the year with the number.
- `notifications_received` counts what regulators passed on to TAIC. The Civil Aviation
  Authority gets thousands of reports a year and passes on only some. Never present it as the
  number of aviation incidents in New Zealand.
- A rise or fall does not by itself show a change in safety. What regulators pass on has
  changed, above all for maritime.
- `active_domestic_inquiries` are inquiries worked on during the year, not only new ones.
  `reports_considered` and `reports_published` are different counts. Do not swap them.
- These four counts are given from 2021/22. For 2018/19 to 2020/21 there are only notifications.
  2016/17 and 2017/18 have notifications and `inquiries_opened`. A missing field was not read
  from that report. It is not zero.
- Counts are as first published. TAIC says it sometimes corrects earlier years.
- `published` is null where TAIC's page gives a date before the year had ended.
- `warnings` says so if the modes do not add to the report's total. If a report cannot be read,
  `partial` is true and `skipped` names the year.
- `trend` starts at 2021/22 unless `--from` is given. From 2016/17 it reads ten reports and
  takes about a minute.
- 2015/16 has its counts by mode only in a chart, so the skill gives the link instead.
- Exit codes: 2 bad input or a year without readable counts, 4 blocked, 5 source down, 6 source
  changed.

Individual inquiries: `nz-aviation-inquiries`, `nz-taic-rail-marine-inquiries`.

[CC BY 4.0](https://taic.org.nz/copyright) unless TAIC says otherwise. The 2025/26 report and older reports including 2016/17 and 2017/18 state
[CC BY 3.0 NZ](https://creativecommons.org/licenses/by/3.0/nz/). Check the licence in each PDF. Credit TAIC and keep the
context. TAIC says its material [must not be used in legal
proceedings](https://taic.org.nz/terms-and-conditions). See [source notes](references/source-notes.md).

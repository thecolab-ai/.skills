---
name: nsw-taronga-talks
description: "Look up advertised keeper talk, animal feed and presentation times and map references at Taronga Zoo Sydney and Western Plains Zoo Dubbo in NSW, Australia. Includes timetable restrictions and Sydney presentation notes. No booking, ticket prices or live session confirmation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Taronga Conservation Society Australia"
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
  thecolab.source_url: "https://www.taronga.org.au/sydney-zoo/whats-on/keeper-talks"
  thecolab.allowed_domains: "www.taronga.org.au,taronga.org.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Taronga keeper timetables

Run from the skill folder. Choose [Sydney](https://www.taronga.org.au/sydney-zoo/whats-on/keeper-talks)
or [Dubbo](https://www.taronga.org.au/dubbo-zoo/encounters-and-experiences/keeper-activities).
The optional activity filter matches part of a timetable or linked
activity card name, or an exact map grid code such as `4J`. Case, accents,
quotes and dash style are ignored.

```bash
python3 scripts/cli.py sydney --activity seals
python3 scripts/cli.py dubbo --json
```

- Quote the time or range as printed in local Australia/Sydney time (AEST or
  AEDT), activity, map reference, linked map and any restriction. Null means
  no restriction printed in that row. Do not infer a daily session.
- Quote a printed `activity_card.schedule` separately from the table time.
  It can state a daily schedule. A missing card or schedule is unknown.
  Disclose `skipped_count` and `skipped` for partial timetables.
- Include Sydney presentation notes. Extra school-holiday sessions can be
  mentioned only there. The same note on two rows describes one presentation
  schedule. Preserve weather conditions. Map references can be in either
  order. The CLI does not check the map itself.
- Report source URL and UTC retrieval time. The timetables are undated.
  Actual operation, holiday dates and cancellations are unknown.
  `total` counts timetable rows for the selected zoo and `returned` counts
  matches. Unmatched activities in a populated timetable exit 2.

© Taronga.org.au. The site links [conditions of sale](https://www.taronga.org.au/about/governance/terms-and-conditions)
and [entry](https://www.taronga.org.au/about/governance/terms-and-conditions-of-entry).
No open licence or commercial reuse grant identified. Check permission for
reuse. See [source notes](references/source-notes.md).

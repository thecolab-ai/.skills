---
name: nz-breakers
description: "Check New Zealand BNZ Breakers basketball fixtures, venues and posted scores against an NBL opponent or by round, including preseason. Personal use only. No live scoreboard, confirmed final status, verified tip-off time zone or tickets."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz,au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "BNZ Breakers"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.nzbreakers.basketball/schedule"
  thecolab.allowed_domains: "www.nzbreakers.basketball"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# BNZ Breakers fixtures and scores

Read the club's [season schedule](https://www.nzbreakers.basketball/schedule)
for personal use only. Run from the repository root.

```bash
python3 skills/nz-breakers/scripts/cli.py --round 13
python3 skills/nz-breakers/scripts/cli.py --opponent Kings
python3 skills/nz-breakers/scripts/cli.py --round 15 --opponent Cairns --json
python3 skills/nz-breakers/scripts/cli.py --venue "Claudelands Arena"
```

Choose a round number (including “Rd 01”), full stage label (such as Blitz
or Preseason), part of an opposing club's name or part of a venue name.
“S.E. Melbourne” and “South East Melbourne” both work. Combine filters to narrow the results.
The schedule includes past and future games. Printed scores are points,
home first. Blank scores mean unknown even after the listed date. Never
infer a final result or a cancellation.

**The schedule does not label its time zone.** Keep the date and displayed
time together and state that the zone is unknown. Do not convert the time
or assume it is local to the venue, including Australian venues.

JSON includes `results` and `meta` with links, UTC retrieval time, listed and
returned counts, latest matching fixture date (`latest_data`) and last
listed date (`schedule_through`). Report any fixtures in `meta.skipped_rows`.
The listed count includes skipped cards and dates cover readable cards only.
Only the single schedule page is covered.
Update time and season completeness are unknown. An empty schedule without verifiable fixtures exits 6. Invalid filters or unmatched
filters on a populated schedule exit 2, access and network failures 4 or 5 and changed layouts 6.

[NBL terms](https://nbl.com.au/pages/nbl-experience-terms-and-conditions)
reserve copyright and permit personal use only. No commercial use, publication,
reproduction or redistribution. See [source notes](references/source-notes.md).

---
name: nz-provincial-rugby-standings
description: "Look up New Zealand NPC rugby standings, team positions, wins, losses, points difference and table points for the season displayed by Rugby Fixtures Today. Excludes playoff results, fixtures and live scores."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Rugby Fixtures Today"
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
  thecolab.source_url: "https://www.rugbyfixturestoday.com/competitions/bunnings-npc"
  thecolab.allowed_domains: "www.rugbyfixturestoday.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand NPC standings

Run from the skill folder with Python 3.

```bash
python3 scripts/cli.py standings --json
python3 scripts/cli.py standings --team Northland
```

Use the published team name. Case, apostrophe style and macrons are optional.
An unknown name returns an input error. Omit the filter to see all names.

Quote the season and the standings section's Updated date (`meta.latest_data`,
calendar date with no time or zone supplied). Retrieval time is UTC. This is a
dated snapshot from [Rugby Fixtures Today](https://www.rugbyfixturestoday.com/competitions/bunnings-npc),
an independent publisher. Freshness since that date is unknown, even when
the page shows later match results. Use the table positions only. First place
doesn't establish the playoff winner. Table points are separate from points
scored for and against. No separate bonus breakdown is published here.

The CLI reads one standings table without paging. Check `partial`, `skipped`
and `warnings` in meta before citing it. Counts refer to table rows before
filtering and returned results after filtering. A missing table, changed header
or unrecognised season fails. Run `scripts/test_contract.py` for offline checks
and `scripts/smoke_test.py` for a bounded live check.

[Dataset notes](https://www.rugbyfixturestoday.com/datasets) say licensing
remains under review. No reuse grant found for the HTML standings on the
[site information page](https://www.rugbyfixturestoday.com/about).

See [source notes](references/source-notes.md) for consistency checks and limitations.

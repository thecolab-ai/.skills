---
name: nz-rugby-fixtures
description: "Look up New Zealand and Australian rugby fixtures and published scores by team or round for Super Rugby Pacific, NZ provincial rugby (NPC) and NRL rugby league. Returns venues and kick-off times in New Zealand time and UTC. Daily third-party data, no live scores, standings or internationals."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz,au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Fixture Download"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://fixturedownload.com/"
  thecolab.allowed_domains: "fixturedownload.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ rugby fixtures and scores

Use `scripts/cli.py` for personal, non-commercial lookups. Choose a season
and at least one of `--team` or `--round`. Combine them to narrow the results.

```bash
python3 skills/nz-rugby-fixtures/scripts/cli.py super 2027 --team Blues --json
python3 skills/nz-rugby-fixtures/scripts/cli.py nrl 2027 --team Warriors --round 1
python3 skills/nz-rugby-fixtures/scripts/cli.py npc 2026 --round 13 --json
```

| Competition | Seasons | Example team |
|---|---|---|
| `super` Super Rugby Pacific | 2026, 2027 | Hurricanes |
| `npc` NZ Provincial Championship | 2026 | Bay Of Plenty |
| `nrl` National Rugby League | 2026, 2027 | Warriors |

- Match the feed team name exactly, ignoring case. An unknown team returns
  the available names. Round numbers include finals where listed.
- Quote the season, opponents in home-away order, venue and source. Times
  are mainland NZ (Pacific/Auckland, NZST or NZDT) even for overseas games.
  JSON also gives UTC. For provisional fixtures quote only the tentative
  UTC date. A missing score is unknown. Scores have no live or final flag.
- [Fixture Download](https://fixturedownload.com/) is a third-party source
  [usually updated once daily](https://fixturedownload.com/view/json/super-rugby-pacific-2027).
  Preserve the coverage warning. Each response covers a single season feed.
  `paging_complete` means the file was read. `partial` flags that the provider
  may omit fixtures, including later finals. No update timestamp is published.
- The [terms](https://fixturedownload.com/terms) permit personal non-commercial
  extracts. Credit the site when sharing with individuals for their personal use.
  Distribution, commercial exploitation, transmission or storage in another
  website or retrieval system requires express written permission. No caching.

See [source notes](references/source-notes.md) for parsing and failure cases.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live
probe. JSON output uses `scripts/provenance.py`.

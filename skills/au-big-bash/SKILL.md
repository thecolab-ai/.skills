---
name: au-big-bash
description: "Look up Australian Big Bash League (BBL) and Women's Big Bash League (WBBL) cricket results by season and team in Cricsheet. Returns match dates, venues, players of the match, margins, ties and eliminator outcomes. No live scores, fixtures or standings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Cricsheet"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://cricsheet.org/downloads/"
  thecolab.allowed_domains: "cricsheet.org"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Big Bash cricket results

From this directory, choose `bbl` for the men's league or `wbbl` for
the women's league. Omit filters for the full competition archive.

```bash
python3 scripts/cli.py bbl --season 2026/27 --team Brisbane
python3 scripts/cli.py wbbl --season 2026/27 --team Sixers --json
```

- Use YYYY/YY or YYYY–YY across the year boundary. Team
  fragments ignore case and can match more than one team. Quote both
  teams, match ID, date, venue and outcome. No time zone conversion
  applies to the published calendar dates.
- Keep runs and wickets distinct. Preserve the method (such as D/L).
  For a tie, report any eliminator separately. A no-result has no winner.
  Stage and match number can be absent. Preserve every published name
  in `player_of_match`. Null means unknown.
- For a partial archive, report `skipped_count` and the match IDs in
  `skipped`. The total includes those matches. Latest date covers the
  verified rows before filtering.
- Report the archive link, latest match date in the whole archive
  (`latest_data`), UTC retrieval time, matching count and archive total.
  The newest matches may be missing. A complete download does not
  guarantee a complete season. No match means unknown coverage.

Credit [Cricsheet](https://cricsheet.org/downloads/). The JSON match data
uses the [Open Data Commons Attribution License 1.0](https://opendatacommons.org/licenses/by/1-0/).
[Cricsheet's terms](https://cricsheet.org/licensing/) require attribution
for public use, identification of the licence and preservation of original
notices. The CLI selects match fields and sorts by date. See
[source notes](references/source-notes.md).

---
name: au-super-netball
description: "Look up Australia's Super Netball fixtures, venues, start times and posted scores by season, team and round on Fixture Download. Excludes live scores, ladders and ticketing."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Fixture Download"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://fixturedownload.com/sport/netball"
  thecolab.allowed_domains: "fixturedownload.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Super Netball

Use [Fixture Download](https://fixturedownload.com/sport/netball) for a season's
listed matches and published scores. Run from this skill directory.

```bash
python3 scripts/cli.py 2026 --round 17
python3 scripts/cli.py 2025 --team Fever --round 17 --city Perth --json
python3 scripts/cli.py 2018 --team "Melbourne Vixens" --round 14
```

Choose the year explicitly. Omit filters to see all listed teams and rounds.
Use either published team label, e.g. West Coast Fever or Fever. Matching
ignores case, accents, quotes and dash styles. Results keep the season's
original spelling. The JSON
view uses numbered rounds even for finals. Times use Sydney by default. Choose
Sydney, Melbourne, Brisbane, Adelaide, Perth, Darwin or Hobart with `--city`.
The selected city's offset accounts for daylight saving where applicable.
Venue time may differ. JSON also includes UTC. System time zone data is required.

Cite the season page and UTC retrieval time. Scores are goals in home then away
order. Quote the listed winner or Draw when supplied. Nulls mean unknown.
Updates are usually daily and can lag or change.
The site gives no update timestamp or guarantee of complete coverage. For example,
2018 ends at round 14. Do not infer cancellations, missing finals or live scores.
Report any partial result with its skipped rows. See [source notes](references/source-notes.md).

[Terms](https://fixturedownload.com/terms) permit personal, non-commercial
extracts. Acknowledge Fixture Download when copying to an individual for their
personal use. Distribution or commercial exploitation needs express written
permission. The code licence does not apply to the data.

Robots.txt excludes /download/ and named crawlers including GPTBot and ClaudeBot, and signals reference use only with no AI training.

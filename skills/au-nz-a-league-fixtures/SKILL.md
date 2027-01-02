---
name: au-nz-a-league-fixtures
description: "Look up A-League Men and Women soccer fixtures and listed scores in Australia and New Zealand by season, club and round. Returns grounds and fixture times in UTC, Sydney and Auckland. No ladders, live play or confirmation of changes."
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://fixturedownload.com/sport/football"
  thecolab.allowed_domains: "fixturedownload.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# A-League fixtures and scores

Read one published [Fixture Download football season](https://fixturedownload.com/sport/football)
with Python 3.10+ and Sydney and Auckland time zone data.

```bash
python3 skills/au-nz-a-league-fixtures/scripts/cli.py men 2026 --team Auckland --round 9
python3 skills/au-nz-a-league-fixtures/scripts/cli.py women 2026 --round 6 --json
python3 skills/au-nz-a-league-fixtures/scripts/cli.py women 2024 --round 27 --json
python3 skills/au-nz-a-league-fixtures/scripts/cli.py men 2025 --team "Auckland FC" --round-label "Grand Final"
```

- Choose men or women and the season **start** year, e.g. 2026 for
  2026/27. Optional team fragments match either club ignoring case.
  An explicit FC suffix requests the whole club name with or without FC.
  Use `--round` for JSON feed numbers or `--round-label` for the preview's
  number or named final. If the rounds conflict, report both as published.
- Report the listed UTC time and conversions for Australia/Sydney and
  Pacific/Auckland with their offsets. These clocks may differ from the
  venue. Midnight UTC could be a placeholder. Report its time as unknown.
- Home goals precede away goals. Keep the listed winner even alongside a
  tied finals score. If flagged as conflicting, quote both the published
  score and winner and say the outcome is uncertain. No tie-break
  mechanism is inferred. Null fields mean
  unknown. No update stamp, live status or confirmation of rescheduling.
- Give both source URLs, UTC retrieval time, season, feed and preview
  counts, returned matches, partial flags, issues and skipped positions.
  Both sources are single-season lists without paging. A past listing
  without a score is flagged. Coverage may change as finals are added.

[Terms](https://fixturedownload.com/terms) allow personal non-commercial
extracts. Credit Fixture Download. Individual third-party copies are only
for personal use with acknowledgement. Distribution and commercial use
require express written permission. Do not transmit or store content in
another website or electronic retrieval system. MIT applies to the code.
See [source notes](references/source-notes.md).

Robots.txt excludes /download/ and named crawlers including GPTBot and ClaudeBot, and signals reference use only with no AI training.

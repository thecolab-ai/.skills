---
name: nz-cheese-awards
description: "Search the 2026 New Zealand Cheese Awards by cheese, producer or category for champion and category trophies, special awards and gold, silver and bronze medals. Covers the published 2026 results only, without prices or stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Cheese Lovers NZ"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://www.cheeseloversnz.co.nz/nz-champions-of-cheese-awards/2026"
  thecolab.allowed_domains: "www.cheeseloversnz.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand Cheese Awards 2026

Run from the skill folder. No authentication required.

```bash
python3 scripts/cli.py --award champion
python3 scripts/cli.py --search "Flat White" --json
python3 scripts/cli.py --award bronze --search "Galactic Gold"
```

Search the published winner and class by substring, ignoring case,
apostrophes and macrons. Sponsor names are excluded from matching.
`--award` accepts `champion` or `category` for the two trophy sections,
`special` for special awards, and `gold`, `silver` or `bronze` for medals.
Without filters all 2026 listings are returned. Add `--json` for structured output.
No match is an error.

Keep the published winner text and category together. A winner can be a
cheesemaker, producer and cheese, or an institution and entry. The same cheese
can appear in more than one class or award. Counts are listings, including
repeat winners. This historical lookup covers only 2026. `latest_data` is the
article's publication date. Retrieval time is UTC.

The [results page](https://www.cheeseloversnz.co.nz/nz-champions-of-cheese-awards/2026)
states copyright Cheese Lovers NZ. No separate reuse licence was linked there.
Fixtures use trimmed page structure with synthetic winners.
See [source notes](references/source-notes.md) for parsing limits.

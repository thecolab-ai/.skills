---
name: auckland-bfm-top-ten
description: "Check Auckland, New Zealand radio station 95bFM’s Top Ten, including historical weekly charts, last week’s positions, NZ artist marks and track search. Station chart only, no voting or national rankings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "95bFM"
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
  thecolab.source_url: "https://95bfm.com/top10"
  thecolab.allowed_domains: "95bfm.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland 95bFM Top Ten

Check the [station chart](https://95bfm.com/top10) or a date from the
[previous charts](https://95bfm.com/top10/previous). One request reads
one chart. The station can go weeks without an update.

```sh
python3 skills/auckland-bfm-top-ten/scripts/cli.py --json
python3 skills/auckland-bfm-top-ten/scripts/cli.py --artist 'MĀ' --json
python3 skills/auckland-bfm-top-ten/scripts/cli.py --date 2026-12-09 --query 'Money Sock'
python3 skills/auckland-bfm-top-ten/scripts/cli.py --date 2026-10-07 --json
```

- Use an exact published date in Auckland, usually a Wednesday. Some
  dates have no corresponding archive URL. Never substitute another week.
  Use `--query` for part of an artist or title, or `--artist` for a whole
  artist credit. Both ignore case, accents, quote styles and dash variants.
  For a short name such as MĀ, substring matching also finds Echomatica.
  Keep the warning and `skipped_positions` if some rows are unreadable.
- Quote the chart date (`latest_data`), rank, title and artist alongside
  the station link and UTC retrieval time. `stale` indicates at least seven
  days since the chart date in NZ. Keep the older chart warning.
- Report `last_week_label` as printed. A dash gives no previous rank.
  A tick is the station's NZ artist mark. A missing mark is inconclusive.

No open licence or commercial reuse terms were identified. The station's
[robots policy](https://95bfm.com/robots.txt) signals search=yes, ai-train=no
and use=reference, with some crawlers disallowed. Use for factual reference
with links only. Check permission for reuse. No voting, playback or tracking.
See [source notes](references/source-notes.md).

Allow at least 10 seconds between 95bFM requests per robots.txt, which excludes /search/ and named crawlers including GPTBot and permits reference use but no AI training.

---
name: nz-history-podcast
description: "Search the History of Aotearoa New Zealand podcast feed by episode number, part or topic. Return publication dates, episode lengths and audio links including the introduction and unnumbered updates. No transcripts, playback or historical fact checking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "History of Aotearoa New Zealand"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://feeds.acast.com/public/shows/646b293a1848550012cb049c"
  thecolab.allowed_domains: "feeds.acast.com,sphinx.acast.com,www.itunes.com,historyaotearoa.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# History of Aotearoa New Zealand podcast

Read the public [RSS feed](https://feeds.acast.com/public/shows/646b293a1848550012cb049c)
linked from the [podcast website](https://historyaotearoa.com/).

```sh
python3 skills/nz-history-podcast/scripts/cli.py --json
python3 skills/nz-history-podcast/scripts/cli.py --query totaranui --json
python3 skills/nz-history-podcast/scripts/cli.py --episode 123 --json
python3 skills/nz-history-podcast/scripts/cli.py --episode 127.3
python3 skills/nz-history-podcast/scripts/cli.py --unnumbered --json
```

- Search for a phrase in titles and descriptions, ignoring case and
  macrons. Matches can be incidental. No speech or transcript search.
- Alternatively use a positive feed number. A whole number includes
  split parts. A dotted number selects one part. A missing number is
  null even when the title has a number, including the introductory
  “0” item. Use `--episode 0` for that title or `--unnumbered` for
  all items without feed numbers. Omit filters for the full feed.
- Return the title, number if present, duration (hours:minutes:seconds),
  publication time in Pacific/Auckland (NZST/NZDT), feed link, audio
  link, UTC retrieval time and warning. Report the publisher's `explicit`
  flag if relevant (null if unknown) and any named skips in `meta.skipped`. Dates describe releases.
  Never infer when a historical event occurred from those dates.

The feed credits © 2025 Thomas Rillstone at verification. Report the
current feed credit. No open licence found. Link to the public metadata
and audio. Do not fetch or reproduce recordings. [Transcripts](https://historyaotearoa.com/transcripts/)
require a separate request outside this skill. See [source notes](references/source-notes.md).

A feed without episode items exits 6 because the publisher supplies no zero count.

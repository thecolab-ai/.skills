---
name: au-abc-podcasts
description: "Find recent episodes on ABC Listen podcast and radio program pages in Australia. Returns listed titles, publication times, durations when supplied and episode links. No audio, transcripts or full archive."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Australian Broadcasting Corporation"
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
  thecolab.source_url: "https://www.abc.net.au/listen/programs/abc-news-daily"
  thecolab.allowed_domains: "www.abc.net.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ABC Listen episode listings

Run from this directory with Python 3.10+ and network access. Copy the
lowercase program slug after `/listen/programs/` from the program page
at [ABC Listen](https://www.abc.net.au/listen). Only standard audio
program collections are supported.

```sh
python3 scripts/cli.py abc-news-daily
python3 scripts/cli.py scienceshow --json
```

- Cite the program collection heading, published episode title, original
  link, UTC publication time and duration in seconds. Null means duration
  unknown. Another program's episode can appear here. Preserve its link.
- Give ABC credit, page URL, UTC retrieval time, returned and scanned
  counts, collection total and any skipped positions. Only the first
  collection page is read. More pages, skipped cards or a newest verified
  publication over 90 days old make coverage partial. `latest_data` is the
  newest verified publication time. State when `newest_over_90_days` is true.
- No schedule, archive search, segment list, transcript or audio. A listing
  cannot establish that the podcast still runs or that playback works.
  Exit 2 means invalid slug or page absent, 4 blocked or rate limited,
  5 network failure and 6 unsupported or unverifiable page.

[ABC Terms of Use](https://help.abc.net.au/hc/en-us/articles/360001548096-ABC-Terms-of-Use)
reserve rights to the ABC and its licensors. Personal non-commercial use
only. Other reproduction or reuse requires prior written permission unless
specifically allowed. MIT covers code. [robots.txt](https://www.abc.net.au/robots.txt)
disallows automated access to this path for named crawlers including
GPTBot and ChatGPT-User. Check that your use is allowed.
See [source notes](references/source-notes.md).

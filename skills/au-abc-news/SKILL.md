---
name: au-abc-news
description: "Read the current ABC News Just In headlines in Australia, with story links, topic labels and listing times. Filter the initial page by phrase. No archive search, full articles or live updates."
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
  thecolab.source_url: "https://www.abc.net.au/news/justin"
  thecolab.allowed_domains: "www.abc.net.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ABC News Australia headlines

Use Python 3.10+ and network access. Run from this directory.

```sh
python3 scripts/cli.py
python3 scripts/cli.py --json
```

- Read the initial [Just In](https://www.abc.net.au/news/justin) list in
  ABC order. Add `--search PHRASE` to match a case-insensitive substring
  of a headline or topic label, including genre tags. An empty topic list
  means no label was supplied. No summaries, images or article text.
- Give ABC credit, the story links, first publication and last update
  times, and UTC retrieval time. All times are UTC. The newest verified
  first publication on the page supplies `latest_data` even when filtering.
- Report matches, scanned cards, skipped positions and collection total.
  Only the initial page is fetched. If more are available, `partial` is
  true and `paging_complete` is false. No match here says nothing about
  older coverage or stories yet to appear.
- Exit 2 means invalid input or no match on a populated page,
  4 blocked, 5 network failure, 6 changed or unverifiable data. Disclose warnings for pages over 24 hours old.

[ABC Terms of Use](https://help.abc.net.au/hc/en-us/articles/360001548096-ABC-Terms-of-Use)
reserve rights to the ABC and its licensors. Personal non-commercial use
only. Other reproduction or reuse requires prior written permission unless
specifically allowed. MIT covers code. [robots.txt](https://www.abc.net.au/robots.txt)
disallows automated access to this path for named crawlers including
GPTBot and ChatGPT-User. Check that your use is allowed.
See [source notes](references/source-notes.md).

A zero total with a matching empty initial collection exits 0. Coverage remains unknown. Conflicting page data exits 6.

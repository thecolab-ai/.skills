---
name: au-sbs-podcasts
description: "Find featured SBS Australia podcast series by title, section, link path or displayed language and category, including multilingual news, language learning and First Nations shows. Return personal search citations to SBS. No episodes, streaming or archive search."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Special Broadcasting Service Corporation"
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
  thecolab.source_url: "https://www.sbs.com.au/audio/podcasts"
  thecolab.allowed_domains: "www.sbs.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# SBS Australia podcast search

Use for personal search and citation. Run from this directory with
Python 3.10+ and network access.

```sh
python3 scripts/cli.py "Learn a language"
python3 scripts/cli.py cantonese --json
```

Search [SBS Podcasts](https://www.sbs.com.au/audio/podcasts) for a
phrase in a displayed series title, section heading, link path, audio
language or category. Case, accents, quotes and dash styles are ignored.
“and” also finds a spaced ampersand. Check `matched_fields` for the
reason each result matched. Only some playlist cards print an
`audio_language` or `category`. Null means unknown. Never infer a
spoken language from the URL alone.

- Cite each result by its original title, section and SBS link. Distinguish
  podcast series from collection links. The same link can appear in
  multiple sections with different labels.
- Include UTC retrieval time, matches, page entry count and any skipped
  positions. No page date supplied. Coverage is partial even when the
  page was read completely. Only featured podcast sections are searched.
  A miss cannot establish that SBS lacks a programme.
- No episodes, audio, summaries, RSS, listening availability or subscription.
  A page with no verifiable podcast links exits 6. Exit 2 means invalid input or no match among published links, 4 blocked, 5 network failure,
  6 changed or unverifiable data.

© SBS. The [SBS terms](https://www.sbs.com.au/aboutus/terms-and-conditions/)
limit retrieval to personal, non-commercial use and restrict copying,
modification and distribution. The [crawler policy](https://www.sbs.com.au/robots.txt)
permits user-triggered search and citation. It disallows automated access
to this path for named training crawlers including GPTBot. Check that
your use is allowed. No bulk collection, datasets, model training or AI
grounding outside search citations without written agreement.
See [source notes](references/source-notes.md).

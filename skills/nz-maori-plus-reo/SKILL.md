---
name: nz-maori-plus-reo
description: "Find shows on New Zealand's MĀORI+ beginner, intermediate and advanced te reo Māori lists or Language Learning page. Public programme titles and links for personal use. No playback, episode availability or broadcast guide."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Whakaata Māori"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.maoriplus.co.nz/categories/language-learning"
  thecolab.allowed_domains: "www.maoriplus.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# MĀORI+ shows by reo category

For personal, non-commercial use. Choose one MĀORI+ category to find
programme pages. `learning` selects Language Learning, a separate list
that can overlap the three reo levels. Use `--query` to match a title
fragment within a category, ignoring case and macrons.

```sh
python3 skills/nz-maori-plus-reo/scripts/cli.py beginner --json
python3 skills/nz-maori-plus-reo/scripts/cli.py intermediate --query ahikaroa
python3 skills/nz-maori-plus-reo/scripts/cli.py advanced --query ako --json
python3 skills/nz-maori-plus-reo/scripts/cli.py learning --json
```

Cite Whakaata Māori, the published category, title, programme and
category URLs, catalogue publication timestamp and UTC retrieval time.
Use the level as MĀORI+ labels it. Count only shows on this page.
If `partial` is true, report the skipped count and names. The page total
includes skipped records. A missing match only covers verified entries.
A listing does not establish access to a season or episode, viewing
rights outside New Zealand, subtitles or a broadcast date. No sign-in,
playback or downloads.

© Māori Television Service. The [terms of use](https://www.maoriplus.co.nz/terms-of-use)
restrict use to lawful, personal, non-commercial purposes. Do not copy,
modify, redistribute or publicly display content without permission or
a legal exception. Link to the programme page. See [source notes](references/source-notes.md).

---
name: nz-storylines-books
description: "Look up titles and credits on New Zealand's 2024–2026 Storylines Notable Book lists for children and young adults by category, title or contributor. Includes te reo Māori and published age labels. No personal recommendations, prices or stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Storylines Children's Literature Charitable Trust of New Zealand"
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
  thecolab.source_url: "https://www.storylines.org.nz/awards/storylines-notable-book-awards/"
  thecolab.allowed_domains: "www.storylines.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Nz Storylines Books

Search one annual [Storylines Notable Book list](https://www.storylines.org.nz/awards/storylines-notable-book-awards/)
at a time. Supported list years are 2024, 2025 and 2026.

```sh
python3 skills/nz-storylines-books/scripts/cli.py 2026 --json
python3 skills/nz-storylines-books/scripts/cli.py 2025 --category te-reo
python3 skills/nz-storylines-books/scripts/cli.py 2024 --query Mawson --json
python3 skills/nz-storylines-books/scripts/cli.py 2026 --query Kupe
```

- Category keys are `te-reo`, `picture`, `junior`, `young-adult` and
  `non-fiction`. Search matches title or credit substrings ignoring case
  and macrons. Both filters narrow results.
- Quote the title, category heading, distinction and credit label together.
  Keep Highly Commended and Honour Book separate from Notable selections.
  Age ranges describe whole categories. Never rank books or infer suitability.
- Include the list year, source URL, page modification timestamp
  (`latest_data`) and UTC retrieval time. A book may be published in a
  different year. The 2026 eligibility dates conflict between the archive
  and annual page. Do not infer publication windows from either.

© Storylines Children’s Literature Charitable Trust of New Zealand, all
rights reserved. [Terms and conditions](https://www.storylines.org.nz/about/terms-conditions/)
cover the site and feeds and disclaim liability. No open licence found.
Cite the source, limit quotation and check permission before reuse.
See [source notes](references/source-notes.md).

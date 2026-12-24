---
name: nz-worksafe-enforcement
description: "Search WorkSafe New Zealand court summaries and accepted enforceable undertakings by year. Returns published names, dates, industries, links and fine wording or undertaking status. No incident totals, legal conclusions or live case tracking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "WorkSafe New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.worksafe.govt.nz/laws-and-regulations/prosecutions/court-summaries/"
  thecolab.allowed_domains: "www.worksafe.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WorkSafe NZ enforcement notices

Use the [court summaries](https://www.worksafe.govt.nz/laws-and-regulations/prosecutions/court-summaries/)
or [accepted enforceable undertakings](https://www.worksafe.govt.nz/laws-and-regulations/enforceable-undertakings/accepted-enforceable-undertakings/)
index. Run from this skill directory.

~~~bash
python3 scripts/cli.py court 2024 --page 2 --json
python3 scripts/cli.py undertakings 2026
~~~

Select a year offered by that index. The latest published years can differ.
The page defaults to 1. Follow next_page with the same year until null.
Report returned and total. A single page can be partial even on the last page.

- Keep title, listed date (NZ calendar), industry and record URL together.
  Include the UTC retrieval time and search URL. The lists have no known
  update date. They may lag and do not establish coverage of all cases.
- Court fine_text preserves the labelled wording with whitespace normalised.
  Dollar amounts are NZD. It can include starting points, several defendants,
  non-monetary outcomes or source errors. Blank means unknown. Do not select
  a final amount, correct figures or infer a conviction.
- Undertaking dates use the displayed publication date. Give the listed
  status without inferring today's position. These dates are not incident dates.
  No judgment text, incident statistics or legal opinions.
- Exit 2 covers invalid or unavailable years and pages, 4 blocked or rate
  limited, 5 unavailable and 6 changed or inconsistent data.

[WorkSafe copyright](https://www.worksafe.govt.nz/about-us/about-this-site/copyright/)
permits accurate reproduction free of charge. Credit WorkSafe New Zealand
and acknowledge copyright when sharing. Avoid derogatory or misleading use.
Third-party material requires separate authorisation. See [source notes](references/source-notes.md).

WorkSafe’s robots.txt excludes /search, outside this lookup.

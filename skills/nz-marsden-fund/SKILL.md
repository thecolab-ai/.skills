---
name: nz-marsden-fund
description: "Search New Zealand Marsden Fund research awards for 2024–2026 by project ID, panel code, title or participating organisation. Get project funding in NZD excluding GST, panel codes and organisations. Excludes funding applications, investigator profiles and allocations to individual institutions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Royal Society Te Apārangi"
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
  thecolab.source_url: "https://www.royalsociety.org.nz/what-we-do/funds-and-opportunities/marsden/awarded-grants"
  thecolab.allowed_domains: "www.royalsociety.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Marsden Fund research awards

Search one published round from the [Royal Society Te Apārangi awards archive](https://www.royalsociety.org.nz/what-we-do/funds-and-opportunities/marsden/awarded-grants).
Run from this skill directory. The site refuses some cloud connections.
Use a home connection if blocked. Stop on rate limits.

```bash
python3 scripts/cli.py 2026 --title "shortfin eel" --json
python3 scripts/cli.py 2025 --project 25-UOA-228
python3 scripts/cli.py 2024 --panel HUM --json
python3 scripts/cli.py 2024 --organisation "Lincoln University" --json
```

- Choose 2024, 2025 or 2026 and one filter. Match full project IDs or full panel codes.
  Titles and organisation names match substrings. Matching ignores case,
  macrons and quote or dash styles. Results retain the published spelling. No match is an error.
- Report the project ID, media title, panel code where listed and
  `funding_nzd_ex_gst` in whole New Zealand dollars excluding GST.
  These are **whole project awards**. An organisation may appear through
  any investigator. Funding shares, lead institutions, payments and annual
  amounts cannot be inferred. No investigator names are returned.
- Cite the Society, round, award page URL, publication date (`latest_data`,
  no time or zone supplied) and UTC retrieval time. The table covers the
  chosen announcement only. Later revisions or cancellations are unknown.
- JSON gives one entry per matching project. `meta.total` counts listed
  projects and `matched` counts returned projects. The table is unpaged.
  Only the 2026 page supplies an independent count and funding total.
  A blank panel is unknown and never matches a panel filter.
- Report `meta.skipped_count` and `meta.skipped` when rows were skipped.
  Affiliations may be incomplete. `funding_total_checked` is true only
  when the table sum was verified against the announcement.

## Source terms

The [award pages](https://www.royalsociety.org.nz/what-we-do/funds-and-opportunities/marsden/awarded-grants)
credit copyright to the Royal Society of New Zealand Te Apārangi. No
general reuse licence was found. Use for reference, link to the page
and check permission before republication or commercial reuse.
[robots.txt](https://www.royalsociety.org.nz/robots.txt) signals
`search=yes,ai-train=no,use=reference`. It disallows automated access
to this path for named crawlers including GPTBot. Check that your use
is allowed. See [source notes](references/source-notes.md).

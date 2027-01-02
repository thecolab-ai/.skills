---
name: nz-hdc-decisions
description: "Find published New Zealand Health and Disability Commissioner (HDC) decisions by year, occupation, provider group or Code right. Returns dates, decision titles, index tags and official links. No breach findings, patient identification or advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Health and Disability Commissioner"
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
  thecolab.source_url: "https://www.hdc.org.nz/decisions/search-decisions/"
  thecolab.allowed_domains: "www.hdc.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Health and Disability Commissioner decisions

Use the [HDC decision index](https://www.hdc.org.nz/decisions/search-decisions/)
to find published New Zealand decisions. Run from this skill directory.

~~~bash
python3 scripts/cli.py 2026 --occupation Midwife --right '4(1)' --json
python3 scripts/cli.py 2026 --right '4(1)' --page 2
~~~

Select an HDC index year from 1998 onward. A decision can appear under
one year with a publication date in a later year. Optionally add one occupation,
one group category with --provider (such as "Medical Centre") and one Code
right. Use the labels in the index filters. Quote spaces and parentheses.
Case, macrons, typographic quotes and dashes are normalised. Both 'Right 4(1)' and '4(1)' work.
The service can ignore invalid values, so the command checks the selections
and the returned tags.

- Give the title, listed date (NZ calendar), official link, index URL and UTC
  retrieval time. latest_data is the newest listed date returned. Index
  update time and coverage are unknown. Dates do not identify when care occurred.
- Preserve the tags. Missing categories are unknown. A right listed on a
  decision does not establish a breach. Avoid identifying parties or inferring
  clinical or legal findings. Only published index entries are searched.
- Page defaults to 1. Follow next_page with unchanged filters until null.
  paging_complete means no further page. Any one page of several is partial.
  Report skipped (count) and skipped_cards (one-based positions on this page)
  with skipped_titles when unreadable or duplicate cards make a page partial. The index shows
  page counts. Total is estimated only on a final page without skips, using
  12 entries per preceding page plus the number returned. It counts listings.
- Exit 2 covers invalid filters and out-of-range pages,
  4 blocked or rate limited, 5 network failure and 6 changed or inconsistent data.

[HDC copyright](https://www.hdc.org.nz/copyright/) permits reproduction for
personal, educational or research use. Obtain prior written permission for
other uses including commercial use. Credit the Health and Disability
Commissioner website in writing and include the publication date. Verify
that date on the decision before reproducing it. Reproduce accurately and
avoid misleading or inappropriate contexts. Exclude the logo and check
rights to linked material separately. See [terms](https://www.hdc.org.nz/terms-conditions/)
and [source notes](references/source-notes.md).

A first page with the selected filters and no list exits 0 as partial, with the total unknown. HDC gives no message, so it cannot confirm there are no matches. Say none were shown, not that none exist. A later page with no list exits 6, since HDC answers out-of-range pages with HTTP 404 (exit 2).

---
name: au-high-court
description: "Search the High Court of Australia judgment index since 1998 by keyword or case number and browse recent decisions. Returns case titles, HCA citations, dates, listed justices and judgment links one page at a time. Excludes single justice lists, full text, hearing dates and legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "High Court of Australia"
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
  thecolab.source_url: "https://www.hcourt.gov.au/cases-and-judgments/judgments/judgments-1998-current"
  thecolab.allowed_domains: "www.hcourt.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# High Court of Australia judgments

Use Python 3.10+ and public internet access to browse the Court's
[Judgments (1998-current)](https://www.hcourt.gov.au/cases-and-judgments/judgments/judgments-1998-current)
index. Use the separate Court pages for single justice decisions or hearing
lists. Never infer outcomes or give legal advice from these listings.

```bash
python3 skills/au-high-court/scripts/cli.py --json
python3 skills/au-high-court/scripts/cli.py --case-number M105/2025
python3 skills/au-high-court/scripts/cli.py --keywords Commonwealth --page 3 --json
```

Omit filters for the index in published order. Choose one Court search
field. Use a registry letter, number and filing year for `--case-number`.
Spaces between parts are accepted, as in `"s 20 / 2025"`.
A judgment may list several matters. Its neutral citation and decision year
can differ from the case number and filing year. Use `--keywords` for
case or party names, including at least one letter or digit. The Court
can return related hits and omit a judgment even when given its exact
citation. For citation questions, compare the `citation` field directly.
Check the linked judgment before citing it. Quote the published bench
from `justices` when present. A missing bench is unknown.

One request returns at most 100 listings. Page numbering starts at 1.
Keep the same search while following `meta.next_page`. Report the page
range and total. Even the final page alone is partial if earlier pages
exist. Report `skipped_count` and `skipped` for damaged listings even if
`paging_complete` is true. Results can move between requests. The index has no update time.
Preserve unknown dates, citations and warnings. Decision dates are calendar dates
as published. Retrieval time in the JSON envelope is UTC.

Invalid inputs exit 2, access refusals 4 and network failures 5. A verified
empty first page of a filtered search exits 0. Unconfirmed empty searches,
other missing counts and changed formats exit 6.
See [source notes](references/source-notes.md).

Credit the High Court of Australia. Identify results as an unofficial copy
of the listing at the returned source URL and retain each original link.
The [terms of use](https://www.hcourt.gov.au/terms-use) allow commercial and
non-commercial reuse with accurate, respectful presentation in context.
Avoid implying official status, affiliation or endorsement. Obtain separate
permission for third-party material.

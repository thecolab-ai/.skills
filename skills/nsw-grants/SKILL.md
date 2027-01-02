---
name: nsw-grants
description: "Find current and upcoming application windows in the NSW Government grants finder, Australia. Search by topic and see listed funding, audiences, dates and links. Excludes announcements, noncompetitive awards and eligibility decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "government"
  thecolab.source_owner: "NSW Government"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.nsw.gov.au/grants-and-funding"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW grants

Run from this directory. Search across grant titles and summaries or omit
the filter for every current and upcoming window in scope.

```bash
python3 scripts/cli.py --search "Infrastructure Grants"
python3 scripts/cli.py --search "Supporting Women in Business" --json
python3 scripts/cli.py --json
```

- Cite the [NSW grants finder](https://www.nsw.gov.au/grants-and-funding),
  the grant URL, UTC retrieval time and Sydney `as_of` time. The index has
  no stated update timestamp. Read the title, summary and listed audiences
  as published. An audience label does not establish eligibility.
- Quote `funding` with its qualifications. It may describe a shared pool,
  a loan, a cap or a range. Null means the finder supplied no usable amount.
  A zero single amount is treated as unknown. Published wording takes
  precedence over numeric fields, which can contain placeholders.
- These are finder windows. `current` means the index range contains the
  query time. `upcoming` means its start is later. `finder_start` and
  `finder_end` are index boundaries in Australia/Sydney with AEST or AEDT
  offset. Null means unknown. Keep the ongoing flag.
- **Never quote the index end as a confirmed application deadline.** Carry
  through `date_warning`. A midnight end may correspond to the day before
  on the grant page. Check that page for dates, times and early closures.
- One grant may have several windows. Report `returned` out of
  `total_windows`, with `total_grants` before local substring filtering.
  Search ignores zero-width characters and matches typographic quotes and
  dashes with their ASCII equivalents.
  If `partial`, give `skipped_count` and `skipped_grant_ids`. Matches for
  those grants are unknown. If no grant matches and some were skipped, the command exits 6.
  Excludes past windows, announcements and noncompetitive award notices.

© State of New South Wales. For current information go to www.nsw.gov.au.
[NSW copyright](https://www.nsw.gov.au/nsw-government/about-website/copyright)
licenses material under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
except government symbols and marks, third-party and otherwise specified
material including NESA content. Retain associated notices. This lookup
selects fields, filters windows and converts timestamps.
See [source notes](references/source-notes.md).

The NSW Government’s robots.txt excludes /search/ and /search? paths, which this lookup does not use.

A verified empty listing exits 0. No grants listed. Other opportunities remain unknown.

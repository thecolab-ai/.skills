---
name: au-arts-funding
description: "Find Australian arts grants, awards and funding opportunities Creative Australia lists as open, opening soon or closing soon, with title search, card dates and program links. Excludes closed rounds, eligibility decisions and deadline confirmation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Creative Australia"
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
  thecolab.source_url: "https://creative.gov.au/investments-opportunities"
  thecolab.allowed_domains: "creative.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Creative Australia grants and opportunities

Search the [Creative Australia directory](https://creative.gov.au/investments-opportunities)
from this folder with Python 3.10+ and Australia/Sydney time zone data.

```bash
python3 scripts/cli.py --find 'Arts Projects'
python3 scripts/cli.py --availability opening-soon --json
```

Choose one directory filter with `--availability` from `open` (default),
`opening-soon` and `closing-soon`. These follow separate site filters.
Omit `--find` to list the entire selected category. It searches titles only,
ignoring case, accents, quotes and dash styles. Total counts all listings in
that filter before title search. Use the card’s `description` for published
amounts and scope where available. It can be null.

Cite the program link, the directory’s availability and full date label,
and the UTC retrieval time. The directory gives no update time or time
zone for its date-only labels. Freshness is unknown. An Open date can
be months before the deadline. Check the program page for limits,
registration requirements, closing times and any changes before relying
on a listing. Missing results do not establish that funding has ended.

An explicit no-results notice for the selected availability with an
empty pager returns 0. Exit 2 indicates invalid input or a title search
with no match in a populated category. Blocked requests return 4,
network errors 5 and unverifiable data 6. No incomplete page sets are returned.
If `meta.partial` is true, report `skipped_count` and `skipped` for unreadable
cards included in the total. An unmatched search with skipped cards exits 6.

[Creative Australia terms](https://creative.gov.au/about-us/corporate-documents/our-policies/terms-and-conditions)
warn of outdated or incomplete material and disclaim responsibility for accuracy.
No open licence identified. Check permission for reuse. MIT covers the code.
See [source notes](references/source-notes.md).

The site’s robots.txt excludes /search/ and permits the funding directory used here.

If an Opening Soon date has passed in Sydney, the listing stays visible with a warning that its current status is unknown.

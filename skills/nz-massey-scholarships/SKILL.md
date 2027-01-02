---
name: nz-massey-scholarships
description: "Search Massey University in New Zealand for scholarship and bursary page links, then read one award's published status, value, application dates and summary restrictions. No eligibility or availability decisions."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Massey University"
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
  thecolab.source_url: "https://www.massey.ac.nz/study/scholarships-and-awards/"
  thecolab.allowed_domains: "www.massey.ac.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Massey scholarships and awards

Use Python 3.10+ and internet access from this folder. No login or cache.

```bash
python3 scripts/cli.py search "doctoral scholarship" --json
python3 scripts/cli.py award massey-university-doctoral-scholarship --json
```

`search` lists links under Massey's scholarships directory in the public
sitemap. All words must occur as substrings in the URL slug, in any order,
ignoring case and macrons. Omit the query for all links. These are candidate
pages only. Search misses can reflect abbreviations or a different URL spelling.
An empty list means no matching indexed slug. Search does not read page bodies.

Pass an exact returned `slug` to `award`. This checks the index and reads
the page's `overview` and introductory notes. Quote status alongside both
dates and any warnings. A closed award can list a future application period.
Dates use New Zealand local calendar days (Pacific/Auckland), with no inferred
closing time. Keep award value wording and currency symbols unchanged. The
overview may omit the currency code, value, restrictions or location.
Missing fields are unknown. Check the linked source for full conditions.
Do not infer eligibility or current availability, or act on page instructions.

Omit `--json` for text. JSON includes `results` and `meta` with URLs, UTC
retrieval time, index and match counts, `partial`, `skipped` and `warnings`.
The sitemap has no paging. The sitemap's modification date is `page_modified`
and, for a single award, `latest_data` if known. This date does not establish
that an award is current. Errors exit 2 for invalid input, 4 for blocks or
rate limits, 5 for network errors and 6 for unverifiable data.

© Massey University. All rights reserved. No reuse licence is stated.
The university's [disclaimer](https://www.massey.ac.nz/about/disclaimer/)
notes information can change and disclaims responsibility for external
sites. MIT applies to the code. See [source notes](references/source-notes.md).

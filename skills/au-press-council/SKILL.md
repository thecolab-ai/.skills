---
name: au-press-council
description: "Find the latest Australian Press Council adjudications or look up a decision number. Gives listed dates, publication names and original ruling links, including multiple documents for one number. No outcome inference or complaints submission."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Australian Press Council"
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
  thecolab.source_url: "https://presscouncil.org.au/latest-adjudications"
  thecolab.allowed_domains: "presscouncil.org.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Press Council adjudications

Run from this directory with Python 3.10+, IANA time zone data and network access.

```sh
python3 scripts/cli.py latest
python3 scripts/cli.py 1550 --json
```

- Use `latest` for the first page of [Latest Adjudications](https://presscouncil.org.au/latest-adjudications).
  Keep Council order. Older pages are excluded and `paging_complete` is false.
- Search the Council's [sitemaps](https://presscouncil.org.au/sitemap.xml)
  for paths starting with `/document/` followed by the number and a hyphen,
  plus known archive exceptions including numeric paths. Check each candidate
  against its adjudication header. A number can have several documents.
  Some URLs omit or misstate the number. A miss cannot establish that the
  Council has no such ruling. Coverage is always partial.
- Cite the number, displayed publication or publications, Council date,
  original link, retrieval time in UTC and © Australian Press Council.
  Report counts and skipped entries. A failed document request leaves
  other verified citations available. A block or rate limit stops further
  requests. If a document map lacks document links, report any verified
  matches with incomplete coverage. An unresolved miss then exits 6.
  Total means first-page listings or
  matching URL candidates plus unreadable index entries. The latest verified Council date returned
  supplies `latest_data`. These are Australian calendar dates with no
  stated time. No inference about article dates, outcomes or liability.
- Exit 2 means invalid input or no candidate in a populated index, 3 missing time zone,
  4 blocked, 5 network failure and 6 changed or unverified data.

[Council terms](https://presscouncil.org.au/terms-conditions) reserve rights
to the creators. For personal information, research or study only. Keep
any saved or printed copies unmodified and include © Australian Press
Council. Other use requires permission. Return citations and link readers
to the original decisions. See [source notes](references/source-notes.md).

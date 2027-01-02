---
name: au-library-catalogues
description: "Search Australian public library catalogues in Monash VIC and Campbelltown NSW for books and other titles by keyword or author. Read first-page formats, catalogue details and available copy counts. No branch stock, account access, reservations or renewals."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,vic"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Monash Public Library Service and Campbelltown Library"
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
  thecolab.source_url: "https://monlib.spydus.com/cgi-bin/spydus.exe/MSGTRNGEN/OPAC/HOME"
  thecolab.allowed_domains: "monlib.spydus.com,campbelltown.spydus.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian library keyword search

Run from the skill folder with Python 3.10+ and network access. The catalogues
can refuse cloud servers. Use a home connection if blocked.

```bash
python3 scripts/cli.py --library monash --keywords 'the dry jane harper'
python3 scripts/cli.py --library campbelltown --keywords 'the dry jane harper' --json
```

Choose Monash in Victoria or Campbelltown in New South Wales. Use title
or author words. The catalogue searches across fields. Check the returned
title, language, format and edition details before quoting a count.
An unrelated title can match the keywords. Numeric titles such as `1984`
also match dates. Add the author to narrow them down. The CLI normalises
curly quotes and dashes before sending the search and keeps macrons.

- Report `meta.returned` of `meta.total`. Only the first page is read.
  When `partial` is true, report any unreadable records by `meta.skipped_count`
  and `meta.skipped`. If `paging_finished` is false, more records exist beyond
  the page. A search miss cannot establish that a book is absent.
- Availability is for the listed record across the library network.
  Null means the catalogue did not display a count, common for digital
  resources. Zero means it displayed zero. Report `reserved` separately
  when shown. The public page gives no
  inventory update time. Cite UTC retrieval time and library name.
- No login, holds, borrower records or branch-level availability.
  See [source notes](references/source-notes.md).

[Monash Public Library Service](https://monlib.spydus.com/cgi-bin/spydus.exe/MSGTRNGEN/OPAC/HOME)
and [Campbelltown Library](https://campbelltown.spydus.com/cgi-bin/spydus.exe/MSGTRNGEN/OPAC/HOME)
display © 2024 Civica Pty Ltd. All rights reserved. No open licence is
stated. Use for individual lookups. No catalogue records are bundled.

Monash robots.txt bars named crawlers including GPTBot and ClaudeBot and signals search=yes, ai-train=no and use=reference.

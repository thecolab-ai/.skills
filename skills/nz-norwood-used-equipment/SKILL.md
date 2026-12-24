---
name: nz-norwood-used-equipment
description: "Look up Norwood’s used tractors and farm machinery listings in New Zealand by brand and region. Returns advertised prices, GST labels and links by page. No stock confirmation, new equipment or valuations."
license: MIT
metadata:
  thecolab.category: "shopping"
  thecolab.source_owner: "Norwood"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.norwood.co.nz/used-equipment/"
  thecolab.allowed_domains: "www.norwood.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Norwood used farm equipment

Run from the skill folder with Python 3.10+ and network access.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --brand Kubota --location Auckland
python3 scripts/cli.py --page 2 --json
```

- Use exact brand and region labels from [Norwood’s search form](https://www.norwood.co.nz/used-equipment/),
  ignoring case. Omit either filter to include all its values.
- Quote the display price in NZ dollars with its GST label, title, location
  and listing link. A missing location is unknown. Cards have no update
  date. A year in the title may describe the machine. Give the UTC retrieval
  time and search URL. Stock, condition and current price remain unconfirmed.
- Each call reads one results page. Report its page number, returned count,
  skipped cards if partial, and the site's total for that search. Repeat
  the filters with `--page` set to `next_page` until `paging_complete`
  indicates the last page. Listings and totals can shift between calls,
  so mention possible omissions or repeats. See [source notes](references/source-notes.md).

Norwood reserves all rights. Its [terms page](https://www.norwood.co.nz/terms-and-conditions/)
says “Standard T&Cs apply.” No open data licence was identified.

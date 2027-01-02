---
name: nz-bestsellers
description: "Check New Zealand weekly book bestseller rankings from Booksellers NZ and NielsenIQ BookData. Find the published top five for NZ or international fiction, non-fiction and children’s books by title, author or ISBN. No stock, unit sales or current shop prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Booksellers Aotearoa New Zealand"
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
  thecolab.source_url: "https://www.booksellers.co.nz/news/nielsen-bookscan"
  thecolab.allowed_domains: "www.booksellers.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ weekly book bestsellers

Read the single public Booksellers NZ page with Python 3.10+ and no key.

```bash
python3 skills/nz-bestsellers/scripts/cli.py --json
python3 skills/nz-bestsellers/scripts/cli.py --category nz-fiction
python3 skills/nz-bestsellers/scripts/cli.py --query "Footrot Flats" --json
```

- Select `nz-fiction`, `nz-nonfiction`, `nz-children`, `international-fiction`,
  `international-nonfiction` or `international-children`. International charts
  exclude NZ books. Ranks 1–5 apply within each chart. Children's charts
  include teens. The source covers participating New Zealand booksellers.
- Chart headings and spaced category names such as `NZ Non-Fiction` also work.
  Search a title, author or ISBN substring (spaces and hyphens optional in ISBNs), ignoring case and
  macrons. Give chart name, rank, title, author, publisher, ISBN and the chart's
  NZD price. Blank or null fields and struck prices are unknown. Ranks stay as published. Retain the warning with affected ranks.
  No sales volumes or current retail offers are supplied.
- JSON uses `meta` and `results` from `scripts/provenance.py`. Include the
  reported week ending Saturday in Pacific/Auckland (`latest_data`), source,
  UTC retrieval time, matched and overall counts and any warning. Report the
  chart as dated. A week or more of lag triggers a warning. See [source notes](references/source-notes.md).

[Booksellers NZ terms](https://www.booksellers.co.nz/terms-and-conditions)
apply. The [chart page](https://www.booksellers.co.nz/news/nielsen-bookscan)
credits copyright to NielsenIQ BookData. Attribute NielsenIQ BookData NZ
via Booksellers NZ. No reuse licence was identified. Check permission for
republication or commercial use.

Report `meta.skipped_count` and `meta.skipped` for omitted positions.
If omissions or unknown search fields could hide the only match, the lookup exits 6.

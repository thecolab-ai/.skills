---
name: nz-building-determinations
description: "Search New Zealand MBIE building determinations by decision number, keyword, primary topic or Building Code clause. Find issued dates, council names, Building Act sections, dispute summaries and links to the full decisions, including notices to fix, pool barriers and weathertightness. No legal advice or compliance assessments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Ministry of Business, Innovation and Employment"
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
  thecolab.source_url: "https://www.building.govt.nz/resolving-problems/resolution-options/determinations/determinations-issued"
  thecolab.allowed_domains: "www.building.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ building determinations

Use the [MBIE register](https://www.building.govt.nz/resolving-problems/resolution-options/determinations/determinations-issued) to find decisions on building disputes. Each decision concerns its own facts. Do not infer the ruling from the summary or apply it to a different property.

```bash
python3 skills/nz-building-determinations/scripts/cli.py filters --json
python3 skills/nz-building-determinations/scripts/cli.py search --keyword 2026/051 --json
python3 skills/nz-building-determinations/scripts/cli.py search --topic "Pool safety" --page 2 --json
python3 skills/nz-building-determinations/scripts/cli.py search --clause E2 --json
```

- Omit search filters for recent decisions. Use `filters` to see current labels and values. Match a topic by its full label or value, and a clause by code, label or value. A clause can be primary or related. A keyword is MBIE’s own search, which can return broad matches. Check the returned number and title. For a short number such as `2026/51`, report any retry as `2026/051`. Filter names accept curly quotes, macrons and varied dashes, including `--clause "Clause E–2"`.
- Give the decision number, NZ issue date, council, summary and PDF link. The CLI returns links and published PDF sizes without reading PDFs. Preserve missing fields as unknown. Earlier decisions may omit the council, summary, topic or Building Act section.
- Report `meta.reported_total`, `page`, `returned` and warnings. Each request returns one page of up to ten decisions. Follow `next_page` with the same filters. Name any skipped records and give `skipped_count`. A last page alone is partial. A count of 1,000 may be capped.
- Omit `--json` for text. Run `scripts/test_contract.py` with Python for offline checks or `scripts/smoke_test.py` for one live page. See [source notes](references/source-notes.md) for coverage and errors.

[MBIE copyright](https://www.building.govt.nz/about-building-performance/copyright) covers Crown material on this site under CC BY 4.0 unless otherwise stated. Attribute the Ministry of Business, Innovation and Employment. Logos, emblems, trademarks, site design and imagery are excluded.

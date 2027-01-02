---
name: nz-building-code
description: "Search New Zealand Building Code clauses by topic or number and retrieve MBIE’s Current version documents for Acceptable Solutions and Verification Methods, including editions, effective dates, PDF links and version history links. No project-specific compliance advice, standard text or historical edition selection."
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
  thecolab.source_url: "https://www.building.govt.nz/building-code-compliance"
  thecolab.allowed_domains: "www.building.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Building Code

Search [MBIE's numbered clauses](https://www.building.govt.nz/building-code-compliance) or get PDF links from a clause page.

```bash
python3 skills/nz-building-code/scripts/cli.py clauses pools --json
python3 skills/nz-building-code/scripts/cli.py documents H1 --json
python3 skills/nz-building-code/scripts/cli.py documents E2 --json
python3 skills/nz-building-code/scripts/cli.py documents E3 --json
```

- Omit the query after `clauses` for the full index. A code alone is exact. A phrase can include the code, title or summary, e.g. `clauses "E2 – external moisture"`. Matching ignores case, accents, quotes and dash styles. This excludes the separate specific-building guides. Report missing titles or summaries from `index_issues`. They appear as null and can limit topic searches. Verified clause links remain usable.
- Give `documents` one clause number. Return titles verbatim with each effective date, PDF and the version history link. Keep each nested `replacement_pages` PDF with its main document. MBIE lists no separate effective date for these links. Some clauses share PDFs. Give the published PDF size and `meta.legislation_url` where present. For A1–A3 MBIE links directly to the clause. Report that single reference when `meta.section` is `Building Code clause`. PDF, history and date fields are null.
- Both lists are unpaged. Counts include skipped entries and exclude nested replacement pages. Report partial results, missing fields and skipped entries. An unreadable replacement list excludes its parent document. Omit `--json` for text.
- Effective dates are NZ calendar dates. `latest_data` is the latest verified effective date for documents and absent for the index. Page currency is unknown. Retrieval time is UTC. Check version history for transitions. Never infer applicability, consent requirements or compliance. No standards, PDF contents or past versions are retrieved.
- Credit the Ministry of Business, Innovation and Employment. [MBIE's copyright notice](https://www.building.govt.nz/about-building-performance/copyright) licenses Crown material under CC BY 4.0 unless otherwise stated. Logos, emblems, trademarks, site design and imagery are excluded.

See [source notes](references/source-notes.md) for limitations.

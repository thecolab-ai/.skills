---
name: au-services-australia-foi
description: "Search the Services Australia FOI disclosure log in Australia for Centrelink, Medicare or myGov documents by subject or LEX number. Returns publication dates, release details and PDF or request links. Excludes archives and document contents."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Services Australia"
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
  thecolab.source_url: "https://www.servicesaustralia.gov.au/freedom-information-disclosure-log"
  thecolab.allowed_domains: "www.servicesaustralia.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Services Australia FOI disclosures

Find Centrelink, Medicare and myGov material on the [current disclosure
log](https://www.servicesaustralia.gov.au/freedom-information-disclosure-log).
No account or key. Make at most one call per ten seconds per the site's
[robots.txt](https://www.servicesaustralia.gov.au/robots.txt).

```bash
python3 skills/au-services-australia-foi/scripts/cli.py "Payment Summary" --access pdf --json
python3 skills/au-services-australia-foi/scripts/cli.py --lex 92581
python3 skills/au-services-australia-foi/scripts/cli.py --lex 92054 --limit 1 --offset 1 --json
```

Search the complete detail cell by case-insensitive substring. Accents are optional.
Straight quotes and hyphens match typographic quotes and dashes. Use
`--lex` with digits or a reference such as `"LEX 92581"` or `LEX92581`
for an exact mention, including cross-references
and internal reviews. Cite the published date and actual record wording.
It may describe several documents or include a different release date.
`access` is `pdf` for a listed PDF, sometimes combining documents, or
`request` for a contact link. No downloads, requests or policy advice.

Each invocation reads the single current table in published order.
`meta.total` counts readable rows, `matched` those passing all filters.
`paging_complete` is false if any rows were skipped. See `skipped_count`
and `skipped` for the count and one-based row numbers. Matches and dates then cover readable rows only,
and a missing LEX is unknown. Use `next_offset` with
`--offset` and `--limit` (1–100, default 10) for more matches. The table
can change between calls. Services Australia generally removes entries
after 12 months and may retain some older ones. A miss says nothing
about archived releases or documents outside the log.

`latest_data` is the page update date, `latest_publication` the newest
published date. Both use Australian calendar dates as printed. Freshness
warnings use Canberra time including daylight saving. Retrieval is UTC.
On a fully readable table, an unmatched subject or access filter and an offset
past the last match return an empty result with a warning. An intact, dated
table without rows exits 0. An unresolved search with skipped rows exits 6.
Exit 2 covers invalid filters, offsets past an empty table and absent LEX numbers in a populated table, 4 blocked or limited,
5 network failure, 6 changed or incomplete data.

[Copyright](https://www.servicesaustralia.gov.au/copyright) © Commonwealth
of Australia, Services Australia. CC BY 4.0 unless otherwise stated,
excluding the Coat of Arms, logo, protected names and symbols, Commonwealth
trade marks, images and identified third-party content. Check rights on
linked documents separately. See [site notices](https://www.servicesaustralia.gov.au/site-notices).

See [source notes](references/source-notes.md) for parsing and freshness checks.

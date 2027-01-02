---
name: vic-museum-collections
description: "Search Museums Victoria collections in Australia for objects, specimens, species and articles, including catalogue display locations, registration numbers, record links and reuse licences. Excludes media downloads, tickets and live gallery availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Museums Victoria"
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
  thecolab.source_url: "https://collections.museumsvictoria.com.au/developers"
  thecolab.allowed_domains: "collections.museumsvictoria.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Museums Victoria collections

Use a catalogue search or a record ID copied from a catalogue URL.
Run from this skill directory.

```bash
python3 scripts/cli.py --id specimens/139139
python3 scripts/cli.py --query dinosaur --on-display --per-page 2 --page 2 --json
python3 scripts/cli.py --query platypus --type species
python3 scripts/cli.py --query trams --type item --per-page 3
```

- The museum ranks search results. Commas separate search terms.
  Optional types are article, item, species and specimen. A registration
  number differs from an ID. Search the number with `--query`.
- One request returns one page of 1–25 records (default 10). Report
  `page`, `total_pages` and `total_matches`. Use `next_page` with the same
  filters and page size to continue. `paging_complete` is true only when
  this response contains every match. Results may change between calls.
- Report the title, registration number if available, record URL and
  modification date. A missing location means unknown. `--on-display`
  reflects catalogue metadata. Check the linked record for context.
  Gallery access and object availability can change after cataloguing.
- The [API guide](https://collections.museumsvictoria.com.au/developers)
  warns of Australia-only access. Access worked at verification but may
  vary by network. Stay below 20 requests per 10 seconds.

[Copyright](https://museumsvictoria.com.au/legals/copyright/) generally
licenses text under CC BY 4.0 unless otherwise indicated. Attribute
Museums Victoria, link the record and its specific licence, and identify
edits. Media have separate rights. The CLI returns metadata only.
See [source notes](references/source-notes.md) for dates, tests and errors.

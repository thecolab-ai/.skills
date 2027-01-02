---
name: nsw-fishing-limits
description: "Look up New South Wales, Australia recreational fishing size, bag and possession limits by species. Shows NSW saltwater and freshwater table groups, season text, footnotes and listed dams for silver perch and catfish. Does not determine legality or cover every closure, marine park or local exception."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "NSW Department of Primary Industries and Regional Development"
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
  thecolab.source_url: "https://www.dpird.nsw.gov.au/fishing/recreational/fishing-rules-and-regs/saltwater-bag-and-size-limits"
  thecolab.allowed_domains: "www.dpird.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW recreational fishing limits

Read NSW DPIRD's [saltwater](https://www.dpird.nsw.gov.au/fishing/recreational/fishing-rules-and-regs/saltwater-bag-and-size-limits)
or [freshwater](https://www.dpird.nsw.gov.au/fishing/recreational/fishing-rules-and-regs/freshwater-bag-and-size-limits)
tables. Run from this folder.

```sh
python3 scripts/cli.py salt tuna --json
python3 scripts/cli.py salt "dusky flathead" --json
python3 scripts/cli.py salt "mud crab"
python3 scripts/cli.py fresh "Murray Cod" --json
python3 scripts/cli.py fresh "silver perch" --json
```

- Search by species or group. Names such as `dusky flathead` and
  `Murray crayfish` also work in the table's reversed order. Try one
  distinctive word if needed. Case, accents, quotes and dashes are normalised.
  Saltwater searches include size and bag text. Report `matched_in` when
  only a condition matched, for example `silver trevally`. A text match
  can be an exception or an exclusion and cannot identify a species.
- Show the matching table title, the full group and the page conditions
  in `meta.notes`. Keep separate lines in the same order within each cell.
  `shared_from_row` points to the first row of a shared cell, counting
  from 1 within that group. Do not add repeated allowances. Preserve all
  units (including centimetres and litres), area restrictions, footnote
  markers, possession and boat limits. A blank is null, a dash stays a dash.
- For freshwater entries referring to listed dams, include both dam tables
  in `meta.listed_dams` and check the exact species in each row. Neither
  the dam lists nor the seasons establish that a specific place is open.
- Include relevant `species_links` and `meta.related` links for measuring
  fish, definitions, protected species or Gazette rules. Only the table
  page is read. If `meta.partial` is true, report `skipped_count` and
  `skipped`. A damaged shared group is omitted together.
- Report `meta.total_groups` (readable groups), `returned`, the source URL, page dateline
  and UTC retrieval time. The dateline is month and year only. The last
  revision and legal effective dates are unknown. This lookup omits
  separate local rules, protected areas and closure notices. Never infer
  permission to fish, including from a missing result or a general limit.

© State of New South Wales. For current information go to [www.nsw.gov.au](https://www.nsw.gov.au).
The [linked copyright policy](https://www.nsw.gov.au/copyright) specifies
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except state
symbols and branding, third-party and separately marked material.
Tables and notes are reformatted. See [source notes](references/source-notes.md).

DPIRD robots.txt allows the fishing pages used here but excludes some research pages and administrative URLs.

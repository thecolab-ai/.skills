---
name: nsw-fishing-gear
description: "Read recreational fishing gear limits, conditions and prohibited methods in New South Wales, Australia. Covers saltwater and freshwater lines, hooks, nets and traps. Excludes catch sizes and site-specific permissions."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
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
  thecolab.source_url: "https://www.dpird.nsw.gov.au/fishing/recreational/fishing-rules-and-regs/perm-prohib-saltwater"
  thecolab.allowed_domains: "www.dpird.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW fishing gear

Run from the skill folder. If the site refuses a cloud server, try a home connection.

```bash
python3 scripts/cli.py saltwater --json
python3 scripts/cli.py freshwater
```

Choose the [saltwater](https://www.dpird.nsw.gov.au/fishing/recreational/fishing-rules-and-regs/perm-prohib-saltwater)
or [freshwater](https://www.dpird.nsw.gov.au/fishing/recreational/fishing-rules-and-regs/perm-prohib-freshwater) page.
Each returns one summary table and the accompanying rules. Keep the table
headings, units, footnotes, exceptions and prohibitions together. Check
`meta.scope`, `meta.conditions` and `meta.prohibited` before quoting a limit.
Distinguish use from possession, hooks from gangs, and bait from artificial
flies or lures. Leave a dash as unspecified.

Report the URL, page month, UTC retrieval time, returned and total row
counts and any skipped rows. Never infer legal currency, local permission
or the absence of other closures. The lookup excludes diagrams, sidebar
material and the contents of linked documents. See [source notes](references/source-notes.md).

© State of New South Wales. For current information go to [www.nsw.gov.au](https://www.nsw.gov.au).
The [copyright policy](https://www.nsw.gov.au/copyright) specifies
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except state symbols,
branding, third-party and separately marked material. Retain related notices.
The tables and fixtures are reformatted extracts.

DPIRD robots.txt allows the fishing pages used here but excludes some research pages and administrative URLs.

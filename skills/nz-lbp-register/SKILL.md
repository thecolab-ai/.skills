---
name: nz-lbp-register
description: "Check a New Zealand Licensed Building Practitioner (LBP) by surname or BP number in MBIE’s public register. Returns listed names, town, region, Licensed? flag and record links. No licence classes, disciplinary decisions or identity matching."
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
  thecolab.source_url: "https://kete-lbp.mbie.govt.nz/advanced-building-practitioner-search/"
  thecolab.allowed_domains: "kete-lbp.mbie.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Licensed Building Practitioners Register

Use the [MBIE public register](https://kete-lbp.mbie.govt.nz/advanced-building-practitioner-search/)
only to find an LBP or check a person's licensing. MBIE limits use under
section 307 of the Building Act 2004 and the Privacy Act 2020. The register
also permits viewing licence history and checking discipline in the last
three years, which this skill leaves to the linked record. No other use,
including prospecting or list building.

From the library root, search by surname without wildcards.

```bash
python3 skills/nz-lbp-register/scripts/cli.py --surname Brook --json
python3 skills/nz-lbp-register/scripts/cli.py --surname Brook --city Auckland --json
```

Optionally narrow a surname lookup with `--first-name`, `--city` or both.
Quote multiword names and towns. The query keeps macrons and normalises
repeated spaces, curly apostrophes and typographic dashes.

For a known practitioner number use `--number` in place of `--surname`, including
the BP prefix. A space or dash after BP is accepted. The register echoes the
query but does not print the number in the result row. Confirm the number and identity on the linked record.

- Quote the displayed **Licensed?** value for each match. The query includes
  practitioners without a current licence. A Yes does not specify classes
  or authorise any particular work. Missing towns or regions are unknown.
- A missing result leaves licensing unknown. MBIE also points to separate
  registers for architects, engineers and some plumbing trades.
- Include the source URL, UTC retrieval time and number of rows. The site gives
  no independent total or update date. Report any `skipped_count` and
  `skipped` row labels alongside partial results. For populated tables, total and paging
  completeness are unknown.
  Page generation time has no stated zone. Keep search URLs and results private.

Credit MBIE, © Crown copyright. The [copyright notice](https://www.lbp.govt.nz/about-us/copyright/)
permits copying lbp.govt.nz material with source and copyright acknowledgement,
excluding linked or third-party material. The Kete portal reserves all rights.
Do not assume permission for other reuse. See [source notes](references/source-notes.md).

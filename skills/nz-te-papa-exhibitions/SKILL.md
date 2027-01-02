---
name: nz-te-papa-exhibitions
description: "Look up exhibitions at the Museum of New Zealand Te Papa Tongarewa in Wellington. Get displayed dates and closure notices, gallery level and exhibition charges. Excludes touring shows, ticket availability and museum admission prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.place: "wellington"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Museum of New Zealand Te Papa Tongarewa"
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
  thecolab.source_url: "https://www.tepapa.govt.nz/visit/exhibitions"
  thecolab.allowed_domains: "www.tepapa.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Te Papa exhibitions in Wellington

From this skill folder, run the list first. Copy the exact ID for a detail lookup.
The examples reflect the programme on the verification date.

```bash
python3 scripts/cli.py list --json
python3 scripts/cli.py show gallipoli-scale-our-war --json
```

- List covers the **Exhibitions at Te Papa** section of the [museum index](https://www.tepapa.govt.nz/visit/exhibitions).
  It includes temporary closures and may include upcoming shows. Always quote
  the notice with the date text. A permanent listing can be closed. Preserve
  approximate dates and the museum's wording. No live door or ticket check.
- List shows only the short notice. For a closed exhibition run show and
  include the introductory `closure_note` with its exact timing. If absent or
  null, the closure period is unknown. Link to the exhibition page.
- Show returns one card with its visitor location and cost text. Dollar amounts
  are NZD. Preserve eligibility and all conditions. Free with museum entry
  can still require paid museum admission. Times are local to Wellington.
- Cite Te Papa, the URL and publication date (`meta.latest_data`) from each page
  used, including `meta.index` for a detail result. Retrieval time is UTC.
  The page date gives no guarantee that the display is accessible today.
- Exit 2 means invalid input or unlisted ID, 4 blocked or rate limited, 5
  unavailable and 6 incomplete or conflicting source data. Never assume free
  admission or open access if a lookup fails.

[Te Papa's copyright and terms](https://www.tepapa.govt.nz/about/collections/all-te-papa-websites/copyright-and-terms-use)
require written permission except for specified uses under NZ copyright law
including private study, research, criticism, review and education. No general
commercial reuse permission. Provide the required website and publication credit.

See [source notes](references/source-notes.md) for parsing and scope.
`scripts/provenance.py` builds envelopes. Run `scripts/test_contract.py` offline
and `scripts/smoke_test.py` for the live check.

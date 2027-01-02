---
name: qld-drought-declarations
description: "Read Queensland, Australia drought declarations from Long Paddock. Find fully or partly declared councils, declaration dates and partial-area descriptions. Does not determine property status, drought severity or assistance eligibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "farming"
  thecolab.source_owner: "State of Queensland"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.longpaddock.qld.gov.au/drought/drought-declarations/"
  thecolab.allowed_domains: "www.longpaddock.qld.gov.au, data.longpaddock.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland drought declarations

From the skill folder, list all current council declarations or use an
exact name from the list, ignoring case.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --council Maranoa
```

Quote the report date (`meta.latest_data`) and each declaration date
(`declared`) separately. These are Queensland calendar dates, AEST
(UTC+10 all year). Retrieval time is UTC. For a partial declaration,
include the complete `area_description`. Never extend it to the whole
council. The listing omits individually droughted properties. A missing
council gives an error and does not establish a property's status.

The [Long Paddock report](https://www.longpaddock.qld.gov.au/drought/drought-declarations/)
is a dated publication. The command rejects an old or inconsistent
report and cannot confirm changes since publication. See
[source notes](references/source-notes.md) for parsing limits.

© State of Queensland. The [copyright terms](https://www.qld.gov.au/legal/copyright)
specify CC BY 4.0 unless otherwise noted. Retain the copyright notice,
credit the State of Queensland and identify the extract. Third-party
material and separately licensed items are excluded.

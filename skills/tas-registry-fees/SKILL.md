---
name: tas-registry-fees
description: "Look up Tasmania registry fees for birth, death, marriage and relationship certificates, registrations, changes of name, corrections, additional searches and postage. No applications or record searches."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "government"
  thecolab.source_owner: "Tasmanian Registry of Births, Deaths and Marriages"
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
  thecolab.source_url: "https://www.justice.tas.gov.au/bdm/fees"
  thecolab.allowed_domains: "www.justice.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tasmanian registry fees

Read the [Births, Deaths and Marriages fee schedule](https://www.justice.tas.gov.au/bdm/fees)
from the skill folder. Omit the filter for all four tables. `--search`
matches a substring of the section, item or description, ignoring case.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --search priority
python3 scripts/cli.py --search "deed of relationship" --json
```

- Quote the item, description, AUD price wording and applicable notes.
  Preserve separate charges, GST labels, included certificates and extra
  search periods. Null description means the table cell was blank.
- The registry lists postage separately. Other channels such as
  [Service Tasmania](https://www.service.tas.gov.au/services/births-relationships-and-deaths/births/apply-for-a-birth-certificate)
  can include registered postage in their published charges. Do not combine
  schedules or calculate totals.
- Include relevant `embedded_notices`, especially closures affecting priority
  service. These may be hidden or out of date. Timing is local to Tasmania
  (Australia/Hobart, AEST or AEDT). No delivery or processing guarantees.
- Cite the source URL, page revision (`latest_data`) and UTC retrieval time.
  The two additional search notes and postage notes accompany every answer.
  `listed` counts fee rows before filtering. `returned` counts matches.
  No personal information, applications, eligibility decisions or payments.

© Tasmanian Government. The [copyright notice](https://www.tas.gov.au/codi)
allows attributed non-commercial downloading, printing and reproduction
with source location. Other uses require permission unless separately
authorised. See [source notes](references/source-notes.md).

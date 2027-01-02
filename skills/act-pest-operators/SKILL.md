---
name: act-pest-operators
description: "Search the Australian Capital Territory list of pest control, weed control and turf management operators by business, operation or environmental authorisation number. Returns the published activity and jurisdiction. No contacts, licence verification or chemical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "government"
  thecolab.source_owner: "ACT Government"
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
  thecolab.source_url: "https://www.data.act.gov.au/d/gg97-ghvs"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT pest and weed control operators

Look up businesses in the ACT Government's [list of pest and weed control
operators](https://www.data.act.gov.au/d/gg97-ghvs). This includes turf
management and aerial weed control.

```bash
python3 scripts/cli.py --operation aerial
python3 scripts/cli.py --business Canberra --operation weed --json
python3 scripts/cli.py --json
```

All filters are optional and combine. Use `--number` for the exact digits
of the environmental authorisation number. Business and operation searches
match fragments, ignoring case and repeated spaces. Search the operation
for a single word like `pest` to include combined labels and spelling
variants such as “Pest Conrol”. Preserve the original wording.

Report the business name, operation, authorisation number and jurisdiction
together. Keep repeated business names separate. The list supplies no
expiry dates or authorisation conditions. A match cannot confirm current
validity, allowed products or licensing. This lookup omits contact details.

Include the source URL, latest row update and retrieval time in UTC.
Give returned and total row counts and any skipped positions and reasons.
An update older than 72 hours triggers a warning. See [source notes](references/source-notes.md).

© Australian Capital Territory. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The CLI selects, filters and reformats published records.

The ACT data portal’s robots.txt asks for one second between requests.

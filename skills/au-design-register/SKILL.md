---
name: au-design-register
description: "Australian design register lookup by design application number. Read IP Australia's product, class codes, recorded status, registration, certification and renewal dates. Excludes ownership, drawings, similarity searches and enforceability decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "IP Australia"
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
  thecolab.source_url: "https://search.ipaustralia.gov.au/designs/search"
  thecolab.allowed_domains: "search.ipaustralia.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian design applications

Supply a nine-digit Australian application number from [Australian Design Search](https://search.ipaustralia.gov.au/designs/search). An AU prefix and a space or dash after the year are optional. Older registration numbers are a separate field and cannot be used for this query.

```bash
python3 skills/au-design-register/scripts/cli.py 202310166
python3 skills/au-design-register/scripts/cli.py 201610001 --json
python3 skills/au-design-register/scripts/cli.py 202311125 --json
```

- Report the application number, product names, all classification codes, recorded status and status date. Preserve class suffixes. Include the detail link and UTC retrieval time. The lookup returns one public record without paging.
- Quote `class_descriptions` by code when needed. Report any `meta.skipped` items. Keep `status_indicators` separate from `processing_status`. A visible summary can have `open_to_public_inspection` false.
- Keep registration and certification separate. Only quote dates supplied by the source. Never calculate a renewal deadline. Null means unknown, even when the status is Registered but the registration number is absent.
- All event dates are calendar dates. `meta.latest_data` is the recorded status date. It can be years old. The page update date and present legal effect are unknown. This lookup omits parties, contact details, drawings and documents.
- Invalid input or a missing page exits 2. A block or service failure exits 4 or 5. The site can respond with HTTP 500 for an unknown number. Report the lookup failure without drawing a conclusion about the record. Inconsistent or incomplete replies exit 6.

Credit IP Australia. The [system disclaimer](https://search.ipaustralia.gov.au/designs/disclaimer) describes general information with potential third-party errors. No open licence for the records was verified. Check [copyright terms](https://www.ipaustralia.gov.au/about-us/about-this-site/copyright) before reuse. See [source notes](references/source-notes.md).

IP Australia’s robots.txt allows /designs paths as an exception to its general restriction.

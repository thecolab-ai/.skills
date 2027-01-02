---
name: nz-pharmacist-register
description: "Search the New Zealand Pharmacy Council register by pharmacist name or registration number. Returns the displayed status, scopes, conditions, qualifications, region and registration date for a single confirmed match. No pharmacy premises, contact details or eligibility advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Pharmacy Council of New Zealand"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://pharmacycouncil.org.nz/search-register/"
  thecolab.allowed_domains: "pharmacycouncil.org.nz,api2.pharmacycouncil.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ pharmacist register

Search the [Pharmacy Council public register](https://pharmacycouncil.org.nz/search-register/)
from this skill directory for an individual check.

~~~bash
python3 scripts/cli.py --name Brook
python3 scripts/cli.py --name Oak --json
~~~

Use at least two characters of a first name or surname. The Council
determines matching. For an exact lookup use --number with the displayed
registration number. Search terms are sent to the public API.
After a verified empty name search the skill may retry spelling variants
such as straight apostrophes, unaccented letters or hyphens. Disclose
`matched_spelling` when present. A similar name cannot confirm identity.

- Multiple name matches return names and numbers only. Confirm the
  intended entry before using --number. The Council supplies no independent
  total or next-page indicator. Give the number displayed and make clear
  that coverage is unknown. Report any skipped search rows. A single
  remaining name in a partial list still needs confirmation by number.
  A missing result cannot establish a status.
- A single match includes the listed status, registration date (NZ calendar),
  scopes, conditions, qualifications and region. Quote the wording and preserve N/A. A missing value
  is unknown. Report any unreadable qualifications or region as unknown
  alongside the verified fields. The registration date is historical. The register gives no
  update date. No practising certificate expiry or eligibility is inferred.
- Cite the register URL, Council and UTC retrieval time. Check current
  details with the Council. Excludes contact details, premises, practitioner
  identifiers other than registration number.
- A verified empty search exits 0. Exit 2 covers invalid input or a number absent from populated results, 4 blocked or rate limited, 5
  network failure and 6 changed or conflicting data.

The [search page](https://pharmacycouncil.org.nz/search-register/) states
Pharmacy Council copyright. No open licence or commercial reuse grant was
identified. Credit the Council and check permission before reuse. See the
[disclaimer](https://pharmacycouncil.org.nz/public/disclaimer/),
[privacy statement](https://pharmacycouncil.org.nz/public/privacy-statement/)
and [source notes](references/source-notes.md).

---
name: au-austrac-registers
description: "Look up Australia's AUSTRAC Remittance Sector Register or Virtual Asset Service Provider Register (VASPs including crypto exchanges) by business name or number. Returns published names, identifiers and condition indicators. No safety or compliance verdict."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "AUSTRAC"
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
  thecolab.source_url: "https://online.apps.austrac.gov.au/rsr/"
  thecolab.allowed_domains: "online.apps.austrac.gov.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# AUSTRAC public provider registers

Use Python 3.10+ from the repository root with network access. Select
[remittance](https://online.apps.austrac.gov.au/rsr/) for money transfer
providers or [vasp](https://online.apps.austrac.gov.au/vaspr/) for virtual
asset service providers. The search goes to AUSTRAC. Use public business
names (3–200 characters) or a complete ABN, ACN or ARBN. Spaces, dots,
dashes and an optional number label are accepted. Keep leading zeros.

```bash
python3 skills/au-austrac-registers/scripts/cli.py remittance 42682611276
python3 skills/au-austrac-registers/scripts/cli.py vasp CoinSpot --json
python3 skills/au-austrac-registers/scripts/cli.py vasp 'ACN 619 574 186' --json
python3 skills/au-austrac-registers/scripts/cli.py remittance money --page 2 --json
```

Report `meta.search_term` if it differs from `meta.query`. Searches fold
accents and macrons, remove enclosing quotes and convert typographic
apostrophes and dashes to ASCII. The register distinguishes spaces from
hyphens. Return names and numbers as listed. The conditions indicator reflects the
search screen. “Not shown” does not establish that no conditions apply.
Conditions text is in AUSTRAC's linked PDFs, outside this lookup. Omit
addresses. Report the register URL and UTC retrieval time. The feed gives
no update date, so currency is unknown. A listing gives no assurance of
identity, compliance or safety.

Each request reads one page of up to 20 entries. Start at page 1, use
`next_page` until null and report `total` as the source search count.
Results can change between requests. Flag any skipped rows and incomplete
coverage. If `cap_reached` is true even after the last page, the search
may omit matches beyond the 200-result limit. Narrow the name or use a
business number. See [source notes](references/source-notes.md).

© AUSTRAC for the Commonwealth of Australia 2026.
[CC BY 4.0 with exceptions](https://www.austrac.gov.au/copyright) for the
logo, Commonwealth Coat of Arms and third-party material. Provider-supplied
data may require separate permission. Results are filtered and reformatted.
Do not imply endorsement.

A verified empty first search page exits 0 with an empty list and a caution about coverage.

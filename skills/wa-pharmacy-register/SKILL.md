---
name: wa-pharmacy-register
description: "Search Western Australia’s Pharmacy Registration Board premises register by pharmacy name, suburb or postcode. Get listed addresses, telephone numbers and conditions flags. Excludes ownership, pharmacist details, dispensing services, stock and opening hours."
license: MIT
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Pharmacy Registration Board of Western Australia"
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
  thecolab.source_url: "https://pharmacyboardwa.com.au/premises-register/"
  thecolab.allowed_domains: "pharmacyboardwa.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WA pharmacy premises register

Search the [Pharmacy Registration Board of Western Australia register](https://pharmacyboardwa.com.au/premises-register/)
using Python 3.10+ and network access from the skill folder.

```sh
python3 scripts/cli.py --suburb Albany
python3 scripts/cli.py --postcode 6003 --json
```

Supply one or more filters. All must match. Use `--name` for part of a pharmacy
name, `--suburb` for the whole locality or `--postcode` for four digits.
Name and suburb ignore case and extra spaces. A postcode can span suburbs.
Keep addresses as printed. Some premises have no state label or a location
outside WA. Nulls mean the register did not supply the field. A “Yes” flag
indicates listed conditions. Check the original for details.

Do not infer which pharmacies are open or provide particular services.
No ownership or pharmacist data is returned. An unmatched search does
not prove a pharmacy is unregistered.

Use `--json` for results with the source URL, page total, match count,
register generation date (`latest_data`) and UTC retrieval time.
The register prints a calendar date without a zone. Freshness checks
use Western Australia time (AWST, UTC+8 year-round) and reject dates over
two days old. Individual record dates and independent totals are unknown.
See [source notes](references/source-notes.md).

## Reuse

The [register footer](https://pharmacyboardwa.com.au/premises-register/)
states “© PRBWA 2025. All Rights Reserved.” No open licence or commercial
reuse permission was identified. Link to the Board and obtain permission
before redistributing its material.

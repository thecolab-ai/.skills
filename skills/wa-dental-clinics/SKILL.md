---
name: wa-dental-clinics
description: "Find Western Australian public general or school dental clinics near a WA suburb or postcode, including phone numbers, street addresses and mobile visit notes. No appointment availability, eligibility checks or current van locations."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "health"
  thecolab.source_owner: "Dental Health Services, Government of Western Australia"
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
  thecolab.source_url: "https://www.dental.wa.gov.au/Find-a-Clinic/"
  thecolab.allowed_domains: "www.dental.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WA public dental clinic finder

Use the [Dental Health Services finder](https://www.dental.wa.gov.au/Find-a-Clinic/)
with Python 3.10+ and network access. Run from the repository root.

```bash
python3 skills/wa-dental-clinics/scripts/cli.py general 6000
python3 skills/wa-dental-clinics/scripts/cli.py school Albany --json
```

Choose `general` for public general dental clinics or `school` for School
Dental Service listings. Enter a four-digit WA postcode or full suburb
name in quotes if it contains spaces. The finder returns its nearest
5, 10 or 20 listings (`--count`, default 5). Locations can be far from
the query. The total is unknown. There is no next page.

Preserve each name, address or mobile visit note, phone and detail link.
A visit note gives a service area. The van's current location is unknown.
The finder gives no update date, hours, available appointments or distance.
Do not infer eligibility or service availability. Private and special needs
searches are outside scope.

JSON contains `results` and `meta`. Include the source URL, UTC retrieval
time and undated, partial coverage warning. Exit 2 means invalid input or
unknown place, 4 blocked or rate limited, 5 network failure and 6 changed
or incomplete output. Treat failures as unknown.

© Dental Health Services, Government of Western Australia. The
[finder](https://www.dental.wa.gov.au/Find-a-Clinic/) displays copyright
without an open licence or commercial reuse grant. Check permission before
redistribution. See the [privacy statement](https://www.dental.wa.gov.au/About-us/Privacy-Statement/)
and [source notes](references/source-notes.md).

---
name: nz-spca-op-shops
description: "Find SPCA op shops in New Zealand by name, suburb, town or postcode. Check second-hand shop addresses, listing notices and published pickup and donation drop-off labels. Excludes animal adoptions, hours, item acceptance rules and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "RNZSPCA"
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
  thecolab.source_url: "https://www.spca.nz/opshops/nearest-op-shop"
  thecolab.allowed_domains: "www.spca.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# SPCA New Zealand op shops

**© RNZSPCA and its licensors.** Keep this acknowledgement prominent in
answers. The [website terms, sections 2 and 7](https://www.spca.nz/terms-and-conditions)
allow personal, informational and non-commercial use with a prominent written
acknowledgement of RNZSPCA rights. Photos and branding have separate restrictions.

From this skill folder, use Python 3.10+ and public network access.

```bash
python3 scripts/cli.py 6037 --service drop-off
python3 scripts/cli.py Auckland --service pickup --json
python3 scripts/cli.py Katikati --json
```

- Omit the place to read the whole directory. A place matches part of a name
  or address, ignoring case and macrons. This cannot find the closest shop
  or infer which suburbs are in a city. Keep postcode leading zeros.
- Use `--service pickup` or `--service drop-off` for explicitly labelled cards.
  Missing labels mean unknown. Preserve notices such as relocation with the
  address. A label gives no assurance of hours, service area or acceptance
  of particular goods. No pickup request or booking is made.
- Report matches and directory total with the source URL and UTC retrieval
  time. The directory is undated. Confirm current details on the shop page.
  There is no separate page of results. An unmatched filter returns an error.

`--json` uses `scripts/provenance.py`. See `references/source-notes.md` for
coverage and checks. `scripts/test_contract.py` runs offline and
`scripts/smoke_test.py` checks the fixture and a single live directory response.

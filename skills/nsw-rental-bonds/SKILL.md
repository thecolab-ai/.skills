---
name: nsw-rental-bonds
description: "Look up weekly rents and counts of new rental bond lodgements for a NSW postcode in Australia by month, dwelling type and bedrooms. NSW Fair Trading monthly records only, excluding advertised listings, refunds and holdings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "NSW Fair Trading"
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
  thecolab.source_url: "https://www.nsw.gov.au/housing-and-construction/rental-forms-surveys-and-data/rental-bond-data"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW rental bond lodgements

Use this for rents reported by agents and landlords at the start of tenancies.
Choose a four-digit postcode. Omit `--month` for the newest listed release or
supply an exact linked month in YYYY-MM format.

```bash
python3 skills/nsw-rental-bonds/scripts/cli.py rents 2000 --dwelling F --bedrooms 2 --json
python3 skills/nsw-rental-bonds/scripts/cli.py rents 2880 --month 2026-11 --dwelling F --bedrooms 2
python3 skills/nsw-rental-bonds/scripts/cli.py rents 2150 --month 2026-01 --json
```

- Report the month, filters, lodgement count and source link. The month is the
  lodgement period in NSW local dates (Australia/Sydney), which may differ
  from the tenancy start. Retrieval time is UTC.
- Each result counts identical dwelling code, bedrooms and weekly rent
  combinations. Rent is an AUD amount per week as text or null for unknown.
  These are new lodgements only. They cannot establish a market valuation,
  current asking rent or number of distinct properties.
- Dwelling codes are F for flat/unit, H for house, T for terrace/townhouse/
  semi-detached, O for other and U for unknown. Other may include rooms,
  garages or car spaces. Preserve unlisted codes without interpreting them.
  Bedroom counts are strings. U means unknown and 0 can include a studio,
  bedsitter, garage or car space.
- The CLI reads one complete workbook without pagination. Metadata gives
  `latest_data` (selected month), `workbook_rows` before filters, matching
  `lodgements` and returned `groups`. A missing postcode or combination is
  an error. Never report it as zero. The default lookup rejects releases
  outside the two preceding calendar months. An explicit month is historical.

Read [the source notes](references/source-notes.md) for attribution and scope.
For workbook downloads, robots.txt disallows automated access to this path; check that your use is allowed.
[NSW copyright](https://www.nsw.gov.au/nsw-government/about-website/copyright) states CC BY 4.0 with exceptions for marks, third-party and separately licensed material. © State of New South Wales. For current information go to www.nsw.gov.au.

Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a single
live lookup after the fixture checks. `scripts/provenance.py` formats results.

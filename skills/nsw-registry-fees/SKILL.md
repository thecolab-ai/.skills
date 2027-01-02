---
name: nsw-registry-fees
description: "Look up New South Wales Registry fees and processing times for birth, death and marriage certificates, name changes, relationships, weddings and other applications. Includes standard and priority columns. No applications or personal records."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "government"
  thecolab.source_owner: "NSW Registry of Births, Deaths & Marriages"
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
  thecolab.source_url: "https://www.nsw.gov.au/departments-and-agencies/births-deaths-marriages/fees-and-processing-times"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW Registry fees and processing times

Use the [Registry schedule](https://www.nsw.gov.au/departments-and-agencies/births-deaths-marriages/fees-and-processing-times) for published charges and application channels.

```bash
python3 skills/nsw-registry-fees/scripts/cli.py birth
python3 skills/nsw-registry-fees/scripts/cli.py name --json
python3 skills/nsw-registry-fees/scripts/cli.py weddings --json
python3 skills/nsw-registry-fees/scripts/cli.py --json
```

Omit the topic for all sections. Choose from `newborn`, `birth`, `marriage`, `single-status`, `family-history`, `death`, `beneficiaries`, `relationship`, `name`, `name-replacement`, `sex`, `adoption`, `parent`, `weddings`, `original`, `pregnancy-loss`, `disaster` or `corrections`.

- Read each section's blocks in order. Tables preserve all cells including the first row, which can carry prices. Keep standard and priority columns separate. A later row may start a new product or change the column meanings. Preserve null (blank), Free, No charge and Not available distinctly.
- Quote AUD amounts, channel and exact duration wording together. Include relevant notes and `meta.conditions`. Processing assumes a complete application and excludes postal delivery. Some tables say weeks while notes mention business days. Report both where flagged and avoid converting or predicting dates.
- Give the source, fee date, page revision and UTC retrieval time. Dates and ceremony times are NSW local (Australia/Sydney). No eligibility decisions, payments, bookings, certificate applications or individual records. See [source notes](references/source-notes.md).

© State of New South Wales. For current information go to www.nsw.gov.au. [NSW copyright](https://www.nsw.gov.au/nsw-government/about-website/copyright) generally permits reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exceptions including government marks and third-party material. Tables and notes are extracted and reformatted.

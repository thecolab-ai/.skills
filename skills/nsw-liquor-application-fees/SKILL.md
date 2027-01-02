---
name: nsw-liquor-application-fees
description: "Look up New South Wales liquor licence application, transfer, variation and authorisation fees by licence type or form ID, including extended trading and approved managers. Excludes annual charges and eligibility decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "government"
  thecolab.source_owner: "NSW Government"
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
  thecolab.source_url: "https://www.nsw.gov.au/business-and-economy/liquor-and-gaming/liquor-licensing/apply-manage/fees/fee-schedule"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW liquor application fees

Read [Liquor licence fees schedule](https://www.nsw.gov.au/business-and-economy/liquor-and-gaming/liquor-licensing/apply-manage/fees/fee-schedule) for published application charges.

```bash
python3 skills/nsw-liquor-application-fees/scripts/cli.py transfers --match AM0321
python3 skills/nsw-liquor-application-fees/scripts/cli.py extended --match AM0020M --json
python3 skills/nsw-liquor-application-fees/scripts/cli.py --match "late fee" --json
python3 skills/nsw-liquor-application-fees/scripts/cli.py --json
```

- Choose `new`, `limited`, `transfers`, `extended`, `conditions`, `amend`, `manager`, `exemptions`, `authorisations` or `other`. Omit for all. Use `--match` for part of a form ID or application description, ignoring case.
- Quote the section, complete application wording, form IDs and all three fee columns in AUD. Several IDs or licence types can share one cell. Preserve the group without assigning individual IDs to specific cases. A null form means no ID shown for that late fee.
- Include all symbol explanations for GST, refunds and CPI. Preserve $0, starred amounts and “Same as application fee” literally. No annual charges, calculations or determination of what applies.
- Give the source link, effective date (NSW local time), UTC retrieval time, warning and any skipped rows. See [source notes](references/source-notes.md).

© State of New South Wales. For current information go to www.nsw.gov.au. [NSW copyright](https://www.nsw.gov.au/nsw-government/about-website/copyright) generally permits reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exceptions including government marks and third-party material. Tables and notes are extracted and reformatted.

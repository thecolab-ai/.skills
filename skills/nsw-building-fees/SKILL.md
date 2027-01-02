---
name: nsw-building-fees
description: "Check New South Wales building and trade licence fees for contractors, supervisors, tradespeople and owner-builders, plus design and building practitioner and engineer registration fees. Includes renewal, variation and restoration. No applications or custom quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Building Commission NSW"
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
  thecolab.source_url: "https://www.nsw.gov.au/business-and-economy/licences-and-credentials/building-and-trade-licences-and-registrations/assessment-process-and-time-frames/fees-for-licences-and-certificates"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW building fees

Choose [licences](https://www.nsw.gov.au/business-and-economy/licences-and-credentials/building-and-trade-licences-and-registrations/assessment-process-and-time-frames/fees-for-licences-and-certificates) for contractor licences, supervisor and tradesperson certificates and owner-builder permits. Use [registration](https://www.nsw.gov.au/business-and-economy/licences-and-credentials/building-and-trade-licences-and-registrations/assessment-process-and-time-frames/fees-for-registration) for design and building practitioners, professional engineers and engineering bodies.

```bash
python3 skills/nsw-building-fees/scripts/cli.py licences --match owner-builder
python3 skills/nsw-building-fees/scripts/cli.py licences --match partnership --json
python3 skills/nsw-building-fees/scripts/cli.py registration --match "professional engineer" --json
```

Omit `--match` for the whole schedule. It matches a case-insensitive substring (dashes match spaces and quotes are ignored) in an item, applicant heading, action (such as renewal or replacement) or listed registration class. Accents are ignored. Use `registration --match "civil engineering"` for the specific class and retain the parent fee label and pathway. A heading may cover several applicants. Verify the individual row label before quoting.

- Give the action, applicant, category, full item including pathway restrictions, and fee in AUD. Respect the source columns in order. If `spans_all_terms` is true the source gives one merged amount, with no separate term prices. Preserve dashes and n/a. Processing and fixed components are included in totals.
- Include applicable notes, conditions and warnings. For example, a company and partnership caption refers to building while the table says trade or specialist. Report the conflict. Some pathways explicitly say unavailable even with fees shown. No custom calculations, eligibility checks or applications.
- Report skipped items and any `meta.class_warning` for partial answers. If the class lists are absent, only the fee tables can be searched and a miss exits 6. Include the source link, financial year, page revision (NSW local dates, Australia/Sydney) and UTC retrieval time. See [source notes](references/source-notes.md).

© State of New South Wales. For current information go to www.nsw.gov.au. [NSW copyright](https://www.nsw.gov.au/nsw-government/about-website/copyright) generally permits reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exceptions including government marks and third-party material. Tables and notes are extracted and reformatted.

The NSW Government’s robots.txt excludes /search/ and /search? paths, which this lookup does not use.

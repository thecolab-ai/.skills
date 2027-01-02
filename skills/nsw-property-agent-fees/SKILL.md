---
name: nsw-property-agent-fees
description: "Check New South Wales property and stock agent licence fees, published online totals, non-refundable processing charges, registration certificates, category additions and auctioneer accreditation. No eligibility decisions or calculated discounts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "housing-and-property"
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
  thecolab.source_url: "https://www.nsw.gov.au/business-and-economy/licences-and-credentials/becoming-a-property-agent/property-and-stock-agents-fees"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW property and stock agent fees

Read [Property and stock agents fees](https://www.nsw.gov.au/business-and-economy/licences-and-credentials/becoming-a-property-agent/property-and-stock-agents-fees) for the published financial year.

```bash
python3 skills/nsw-property-agent-fees/scripts/cli.py class-2 --match "restoration 3 years"
python3 skills/nsw-property-agent-fees/scripts/cli.py certificate --json
python3 skills/nsw-property-agent-fees/scripts/cli.py corporation --match "5 years" --json
python3 skills/nsw-property-agent-fees/scripts/cli.py --json
```

- Choose `class-1`, `class-2`, `certificate`, `category` (add a category), `corporation` or `auctioneer`. Omit for all. The optional `--match` searches the transaction and item text, ignoring case, accents, quotes and dash style. You can combine whole words in either order, e.g. `5-year renewal`. Use `new` to exclude renewals.
- Give the transaction, term or application type, conditions and AUD totals together. Keep the online option as printed. Some figures appear inconsistent with the general discount wording. Do not recalculate them or infer online availability. Processing fees are already part of the total.
- Keep the stock-only certificate renewal separate from exceptional extensions and restoration. Quote the application notes on mutual recognition where shown. No eligibility decisions or applications.
- Include the source URL, financial year, visible update date (NSW local time), UTC retrieval time, warning and any skipped or missing rows. If outside the stated period, mark current charges unknown. See [source notes](references/source-notes.md).

© State of New South Wales. For current information go to www.nsw.gov.au. [NSW copyright](https://www.nsw.gov.au/nsw-government/about-website/copyright) generally permits reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exceptions including government marks and third-party material. Tables and notes are extracted and reformatted.

The NSW Government’s robots.txt excludes /search/ and /search? paths, which this lookup does not use.

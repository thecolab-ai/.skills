---
name: nz-property-file-fees
description: "Check New Zealand property file request fees, delivery conditions and published turnaround times in Tasman, Mackenzie and Tauranga. No LIM prices, private records, file orders or payments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "tasman,canterbury,bay-of-plenty"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Tasman District Council, Mackenzie District Council and Tauranga City Council"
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
  thecolab.source_url: "https://www.tasman.govt.nz/my-property/property-information/viewing-a-property-file"
  thecolab.allowed_domains: "www.tasman.govt.nz,www.mackenzie.govt.nz,www.tauranga.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Property file fees and turnaround

Check one council's published property file charges for personal, non-commercial use.
The command reads public fee information only. It never requests a file.

```bash
python3 scripts/cli.py tasman
python3 scripts/cli.py mackenzie --json
python3 scripts/cli.py tauranga --json
```

Return each relevant `item` with its `amount_nzd` (NZ dollars) and `meta.conditions`.
Keep turnaround times separate from link expiry. No estimate guarantees delivery.
Do not calculate a bill or assume a file contains any particular documents.

- **Tasman** publishes discount amounts without spelling out net prices. Preserve the wording. Give both the backlog notice and the timeframe after proof of payment, with the warning that actual timing is unknown.
- **Mackenzie** distinguishes owners, other requesters and optional USB. The viewing turnaround is by town. The council does not specify whether those are working days. Retain the written request requirements, link expiry, need to request again after expiry and possible repeat charge.
- **Tauranga** gives a GST-inclusive price, download method and cross-lease and unit title coverage. The effective date and freshness are unknown.

Quote the council and copyright, `source_url`, UTC `retrieved_at` and `latest_data` where supplied.
Dates are local to New Zealand (Pacific/Auckland). Tasman gives an effective date,
Mackenzie a fee year. `meta.total` counts verified property file fee rows.
If `meta.skipped` is positive, name the affected fees from `meta.skipped_items`.
Their amounts are unknown.
See [source notes](references/source-notes.md).

## Reuse

[Tasman](https://www.tasman.govt.nz/my-council/about-us/terms-and-conditions/website-terms-of-use)
and [Mackenzie](https://www.mackenzie.govt.nz/pages/terms-of-use) allow personal,
non-commercial use. Acknowledge the council and copyright, reproduce accurately
and avoid derogatory, harmful or misleading use. Obtain written permission for
other uses. Third-party material has its own rights.

[Tauranga](https://www.tauranga.govt.nz/terms-of-use) limits reuse to personal,
informational, non-commercial purposes. Reproduce accurately with source and
copyright credit. Avoid derogatory or misleading use. Republishing, framing
or reformatting on another site requires express written permission.

Mackenzie’s robots.txt excludes administrative and special query paths outside this lookup.

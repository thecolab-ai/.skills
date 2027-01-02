---
name: act-licence-fees
description: "Read Australian Capital Territory driver and rider licence fees from Access Canberra, including learner, provisional, full licence, replacement, driving assessment and history charges. Includes fees date and cancellation conditions. No registration charges or personal quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "transport"
  thecolab.source_owner: "Access Canberra"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.accesscanberra.act.gov.au/driving-transport-and-parking/vehicle-and-transport-related-fees/driver-licence-fees"
  thecolab.allowed_domains: "www.accesscanberra.act.gov.au,creativecommons.org"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT driver licence fees

Run once from the skill folder to read the [Access Canberra fee schedule](https://www.accesscanberra.act.gov.au/driving-transport-and-parking/vehicle-and-transport-related-fees/driver-licence-fees). Use the full output for related questions.

```bash
python3 scripts/cli.py all --json
```

Replace `all` with `learner`, `provisional`, `full`, `other` (probationary and restricted), `replacement`, `assessment` or `history` for one table. Omit `--json` for text. Give the table heading, full item including conditions, AUD fee as printed, schedule date, retrieval time (UTC) and link. Preserve Nil, non-refundable wording and timing conditions on booking changes or cancellations. The skill excludes concessions, refund calculations, eligibility decisions and vehicle registration fees.

When `meta.partial` is true, report the count and names in `meta.skipped` for the whole schedule, even when viewing a single group. Amounts on those rows are unknown. The total includes skipped entries.

Access can intermittently return 403. No charge is verified on failure. Allow at least 20 seconds between requests per [robots.txt](https://www.accesscanberra.act.gov.au/robots.txt).

Credit Access Canberra, © Australian Capital Territory, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Copyright and disclaimer](https://www.accesscanberra.act.gov.au/copyright-and-disclaimer) excludes third-party material, some branding and content with separate terms. The CLI and trimmed fixture select tables, remove markup and normalise whitespace. See [source notes](references/source-notes.md).

Report any empty tables in `meta.empty_tables` with partial results.
Charges there remain unknown. A request with no readable fees exits 6.

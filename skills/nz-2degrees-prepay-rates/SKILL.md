---
name: nz-2degrees-prepay-rates
description: "Check 2degrees New Zealand standard prepay rates for calls, SMS, MMS, mobile data and special numbers from NZ. Returns GST-inclusive charges, billing increments and Visitor SIM notes. Excludes bundle prices, roaming and bill calculation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "2degrees"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.2degrees.nz/termsofuse/personal/plan-terms/prepay-plan-terms"
  thecolab.allowed_domains: "www.2degrees.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# 2degrees standard prepay rates

Read section 5 of the [2degrees Prepay Plan Terms](https://www.2degrees.nz/termsofuse/personal/plan-terms/prepay-plan-terms).
The site refuses some cloud servers. Run from a home connection.

```bash
python3 skills/nz-2degrees-prepay-rates/scripts/cli.py
python3 skills/nz-2degrees-prepay-rates/scripts/cli.py --service data --json
python3 skills/nz-2degrees-prepay-rates/scripts/cli.py --service 233 --json
```

Omit `--service` for all services. Search by service name fragment or whole
phone number with optional spaces. "233" and "7233" are distinct.
A complete table also supports literal number fragments such as "08303".
"0800" includes both the tollfree entry and the spaced Customer Care number.
If `meta.warning` mentions fragments, check each full number before quoting
a rate. Numeric searches on partial tables require a whole number.
"New Zealand"
also matches "NZ". "Text", "texts" and "SMS" match both SMS and text labels,
including special numbers and satellite services. Read every matching row. For instance, the rate associated
with a picture message can differ from general mobile data charges.

If `meta.partial` is set, report `meta.skipped_count` and the service names
in `meta.skipped`. The total includes skipped rows. A search with no verifiable
match in a partial table exits 6.

Report NZD including GST, the exact billing unit and the returned New Zealand
use, rounding and Visitor SIM conditions. Keep the terms start date separate
from the article update (`meta.latest_data`) and UTC retrieval timestamp.
Include the URL and any age warning. The date applying to an individual
charge is unknown. No roaming rates, bundles or estimates of a customer's bill.

© Two Degrees Mobile Limited. The [site terms](https://www.2degrees.nz/termsofuse/site-terms-of-use)
permit own non-commercial use. Other use, changes, reproduction or distribution
require written permission. See [source notes](references/source-notes.md).

Run `scripts/test_contract.py` with Python for offline checks or
`scripts/smoke_test.py` for fixtures and one live request.

The exclusions in the 2degrees robots.txt do not cover the public prepay terms.

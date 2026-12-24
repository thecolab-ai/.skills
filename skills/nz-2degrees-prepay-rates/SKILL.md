---
name: nz-2degrees-prepay-rates
description: "Check 2degrees New Zealand standard prepay rates for calls, SMS, MMS, mobile data and special numbers from NZ. Returns GST-inclusive charges, billing increments and Visitor SIM notes. Excludes bundle prices, roaming and bill calculation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "shopping"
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
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# 2degrees standard prepay rates

Read section 5 of the [2degrees Prepay Plan Terms](https://www.2degrees.nz/termsofuse/personal/plan-terms/prepay-plan-terms).
The site refuses some cloud servers. Run from a home connection.

```bash
python3 skills/nz-2degrees-prepay-rates/scripts/cli.py
python3 skills/nz-2degrees-prepay-rates/scripts/cli.py --service data --json
```

Omit `--service` for all services. It matches literal text in service names
ignoring case. Read every matching row. For instance, the rate associated
with a picture message can differ from general mobile data charges.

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

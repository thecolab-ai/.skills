---
name: qld-baby-by-the-beach
description: "Check Gold Coast, Queensland, Australia baby and beach equipment hire at Baby by the Beach Hire, including portacot and pram prices by stay length and the published delivery minimum. No availability, safety advice or booking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "retail"
  thecolab.source_owner: "Baby by the Beach Hire"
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
  thecolab.source_url: "https://www.babybythebeachhire.com.au/pages/pricelist"
  thecolab.allowed_domains: "www.babybythebeachhire.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Baby by the Beach Hire, Gold Coast

Use the [price list](https://www.babybythebeachhire.com.au/pages/pricelist)
to look up hire rates by part of an item or group name, ignoring case.
Run from this skill directory.

```sh
python3 scripts/cli.py portacot
python3 scripts/cli.py capsule --json
python3 scripts/cli.py stroller
```

Return all matching rows from the single table. Each price in AUD covers
**the entire stated period**. Preserve night bands and the capsule's
separate monthly options. The installation service has a separate rate.
Keep extras printed in item labels. Cot linen, delivery, dates and options
can affect the amount payable. No quote, availability check, booking,
fitting instructions or product suitability assessment.

Include the [FAQ](https://www.babybythebeachhire.com.au/pages/faq)
delivery order minimum and collection condition. The minimum is separate
from delivery charges. Do not assume delivery is available or free.
Give both sources, total and matched price rows and UTC retrieval time.
`latest_data` and `faq_modified` are sitemap changes with offsets. The FAQ
is older than the price guide at verification. Neither has a fee effective
date. Confirm current charges with the provider.

Exit 2 for invalid input or no match, 4 blocked or rate limited, 5 network
failure and 6 changed, stale or incomplete data. JSON errors have no rows.

Baby by the Beach Hire claims copyright. Its
[terms and conditions](https://www.babybythebeachhire.com.au/pages/terms-conditions)
cover hiring, returns and possible extra charges. No open licence or
commercial reuse permission identified. See [source notes](references/source-notes.md).

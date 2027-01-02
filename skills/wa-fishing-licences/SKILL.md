---
name: wa-fishing-licences
description: "Western Australian recreational fishing licence fees by activity, with DPIRD concession criteria, the under-16 freshwater exception, multi-activity discount and licence duration. Excludes eligibility decisions, calculated prices, closures and applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Western Australian Department of Primary Industries and Regional Development"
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
  thecolab.source_url: "https://www.dpird.wa.gov.au/individuals/recreational-fishing/get-a-recreational-fishing-licence/"
  thecolab.allowed_domains: "www.dpird.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WA recreational fishing licence fees

Look up what [DPIRD lists](https://www.dpird.wa.gov.au/individuals/recreational-fishing/get-a-recreational-fishing-licence/) for a licence activity in Western Australia.

```sh
python3 scripts/cli.py --activity boat
python3 scripts/cli.py --activity freshwater --json
```

Omit the filter for the complete fee list. Activity matches part of a name, ignoring case. Include the listed AUD amount and activity guide URL with the applicable source conditions in `meta.conditions`. Preserve the under-16 freshwater exception with the concession list, including its numbering. The multi-activity discount refers to a single transaction. Report the published terms without combining discounts, calculating fees or deciding who may fish.

The page has an older modification timestamp. `latest_data` is that timestamp with its offset. **The effective date and current validity of these fees are unknown.** Check the linked application form and confirm with DPIRD. The page specifies a duration from payment receipt. WA uses AWST (UTC+8) year-round. JSON also includes retrieval time in UTC, source URL, total and returned counts. Unknown activities or missing required sections return errors.

Excludes applications, payments, gear marking, catch limits and fishing closures. The commercial-holder note concerns recreational fishing only.

Under the [department's terms](https://www.dpird.wa.gov.au/terms-of-use/), commercial reproduction or reuse requires prior written permission, subject to stated exceptions. Respect fair dealing limits. MIT covers code only. See [source notes](references/source-notes.md).

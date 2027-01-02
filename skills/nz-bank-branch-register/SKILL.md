---
name: nz-bank-branch-register
description: "Look up a New Zealand bank or branch by two-digit bank number or six-digit national clearing code in the Payments NZ Bank Branch Register. Published names, addresses and status codes only. No account numbers, payment checks or opening hours. Personal use only."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Payments NZ"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.paymentsnz.co.nz/resources/industry-registers/bank-branch-register/"
  thecolab.allowed_domains: "www.paymentsnz.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Bank Branch Register

For personal use, look up a public two-digit bank number or a six-digit
national clearing code from the [Payments NZ register](https://www.paymentsnz.co.nz/resources/industry-registers/bank-branch-register/).
Preserve leading zeroes. Never request or pass account numbers or private details.

```bash
python3 skills/nz-bank-branch-register/scripts/cli.py 01-0034
python3 skills/nz-bank-branch-register/scripts/cli.py 38 --page 2 --json
```

The hyphen between bank and branch is optional. The CLI downloads the
monthly CSV and filters locally. Each page contains up to 20 matching
entries in file order. Report the edition (`latest_data`, NZ calendar
date), UTC retrieval time, source URL, page and match count (`total`).
`register_total` counts all downloaded rows. `next_page` is null at the
end (`paging_complete` true). Earlier pages remain separate.

Give the bank, branch information, address and register codes as listed.
Nulls mean unknown. Avoid interpreting status or retail codes. Entries
can describe a head office or online service. They do not verify public
access, payment details, account validity or opening hours.

© Payments NZ. [Terms of use](https://www.paymentsnz.co.nz/terms-of-use/)
allow viewing, saving, copying and printing for personal use only.
Other use, changes or distribution, including commercial use, require
written permission. Third-party material requires the owner's prior
consent. See [source notes](references/source-notes.md).

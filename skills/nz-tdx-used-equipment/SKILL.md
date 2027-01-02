---
name: nz-tdx-used-equipment
description: "Check TDX New Zealand used excavators and construction equipment by category, model or reference. Returns listed hours, NZ dollar prices with GST labels and links. Flags conflicting listings. No valuation, condition or stock verification."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "TDX Ltd"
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
  thecolab.source_url: "https://www.tdxltd.co.nz/used"
  thecolab.allowed_domains: "www.tdxltd.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# TDX used construction equipment

Use Python 3.10+ and network access from the skill folder.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --category Excavators --query Volvo
```

- Read [TDX's used equipment list](https://www.tdxltd.co.nz/used). Match
  `--category` exactly or `--query` anywhere in the title including
  model and reference. Codes such as `EC 480 DL` also match `EC480DL`.
  Both ignore case. Categories with the same name
  are searched together.
- A zero count must agree with the corresponding empty category. Report
  an empty result only when all groups in scope list zero items.
- Give the listing link, displayed hours if present, and NZ dollar price
  with its GST label. Quote the UTC retrieval time. The list is undated.
  The `year` field comes from a leading “Used YYYY” in the title and is
  null otherwise. Stock and condition are unverified.
- Report source total, verified count and returned matches. If partial,
  name the skipped references and links. Repeated references may have
  conflicting prices. Treat them as unknown even when only one copy
  matches the filter. See [source notes](references/source-notes.md).

[TDX copyright notice](https://www.tdxltd.co.nz/info/copyright) restricts
copying, transfer, distribution and storage without prior written permission
except for strictly private purposes or where otherwise indicated. It
prohibits modifications to website content. No open licence found.

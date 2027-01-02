---
name: nz-quic-broadband
description: "Read Quic Broadband NZ home fibre plans, GST-inclusive monthly charges, setup fees and advertised upload and download speeds for standard fibre and Hyperfibre. No address checks, orders, actual speed tests or recommendations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Quic Broadband"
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
  thecolab.source_url: "https://www.quic.nz/"
  thecolab.allowed_domains: "www.quic.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Quic Broadband NZ

Read the Standard and Hyperfibre tabs on [Quic's homepage](https://www.quic.nz/).

```bash
python3 skills/nz-quic-broadband/scripts/cli.py
python3 skills/nz-quic-broadband/scripts/cli.py --service hyperfibre --json
```

Omit `--service` for both tabs or choose `standard` or `hyperfibre`.
Use `--json` with either. Give plan name, monthly price and separate
one-off setup fee in NZD including GST. Preserve the Mbps or Gbps units
on both advertised speeds. Data is uncapped subject to acceptable use.
No address check, installation quote, equipment costs, add-ons or
performance guarantee.

Quote the source link and UTC retrieval time. The site gives no price
effective date (`meta.latest_data` is null). Any page cache timestamp
has an unknown zone and does not date the prices. Both tabs are read
together without pagination. `total` covers both and `returned` counts
matching plans. If fetching or validation fails, report prices as unknown.

Copyright Quic Broadband. [Fees and terms](https://www.quic.nz/fineprint/)
allow service and price changes and prohibit infringing intellectual
property rights. No open licence or commercial reuse grant identified.
See [source notes](references/source-notes.md).

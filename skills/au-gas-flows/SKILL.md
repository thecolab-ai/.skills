---
name: au-gas-flows
description: "Look up Australian gas pipeline receipts and deliveries by pipeline, connection point, direction and gas day in the Gas Bulletin Board. Includes quality flags and missing points. Does not report live flows, nominations or spare capacity."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Australian Energy Market Operator (AEMO)"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://nemweb.com.au/Reports/Current/GBB/GasBBPipelineConnectionFlowLast31.CSV"
  thecolab.allowed_domains: "nemweb.com.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian gas pipeline flows

Read the [AEMO Gas Bulletin Board connection flow report](https://nemweb.com.au/Reports/Current/GBB/GasBBPipelineConnectionFlowLast31.CSV)
with Python 3 and the standard library. Omit filters for all points on
the latest reported gas day. Use an exact pipeline name (case insensitive)
or facility ID and optionally `--day YYYY-MM-DD` within the rolling month.
Combine `--pipeline` with `--point` (exact connection point name or ID)
and `--direction RECEIPT` or `--direction DELIVERY`. Each works alone too.
A point name may cover several IDs or directions. Without a day, use
the latest reported day for the selection. Quote the warning when
the newer file day lacks those records. An explicit
day never falls back to another day.

```bash
python3 skills/au-gas-flows/scripts/cli.py --pipeline AGP --point Mereenie --direction RECEIPT
python3 skills/au-gas-flows/scripts/cli.py --pipeline 523201 --json
```

- Quote the gas day, pipeline, point ID, quality and flow direction as
  published. RECEIPT means into the pipeline, DELIVERY means out. Names
  alone can suggest the opposite. Volumes are energy in terajoules (TJ)
  for that gas day. Last updates use AEST (UTC+10) and retrieval uses UTC.
- Only OK rows with a valid amount supply a usable quantity. Report null as unknown, even
  where the source shows zero. Report omitted rows, missing points and partial coverage.
  Do not sum receipts and deliveries into a throughput figure.
  See [source notes](references/source-notes.md) for quality and dates.

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow use for any purpose with accurate attribution of AEMO and its material.
Confidential and third-party-owned commissioned reports are excluded.
Credit Australian Energy Market Operator, Gas Bulletin Board Pipeline
Connection Flow, including the 21–22 December 2026 fixture excerpt.

A complete CSV header followed by a line ending and no records returns an empty list. Coverage and measurements remain unknown. Malformed files fail validation.

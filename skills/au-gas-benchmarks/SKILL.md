---
name: au-gas-benchmarks
description: "Read recent Australian Gas Supply Hub firm day-ahead price benchmarks by gas day for Wallumbilla, South East Queensland, Moomba, CUL and WIL. Excludes provisional prices, individual trades, retail tariffs and STTM prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld,sa"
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
  thecolab.source_url: "https://nemweb.com.au/Reports/Current/GSH/Benchmark_Price/"
  thecolab.allowed_domains: "nemweb.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian gas benchmarks

Read [AEMO's daily benchmark report](https://nemweb.com.au/Reports/Current/GSH/Benchmark_Price/)
using Python 3 and the standard library. The default is the latest
published gas day, which can be tomorrow. Use `--day YYYY-MM-DD` for
a day in the latest 30 or filter by location code (WAL for Wallumbilla,
SEQ for South East Queensland, MOOMBA, CUL or WIL).

```bash
python3 skills/au-gas-benchmarks/scripts/cli.py
python3 skills/au-gas-benchmarks/scripts/cli.py --location WAL --json
```

- Report location, gas day and firm day-ahead benchmark in AUD/GJ.
  Give the report issue time and row change time in AEST (UTC+10) and
  retrieval time in UTC. Gas days are source calendar labels.
- [AEMO's benchmark methodology](https://aemo.com.au/-/media/files/gas/gas_supply_hubs/market_operations/gsh-benchmark-price-methodology.pdf?la=en#page=3)
  allows for days without qualifying trades. A firm benchmark alone
  cannot establish a transaction, volume or available price. See
  [source notes](references/source-notes.md).

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow use for any purpose with accurate attribution of AEMO and its material.
Confidential and third-party-owned commissioned reports are excluded.
Credit Australian Energy Market Operator, Gas Supply Hub Benchmark Price,
including the fixture excerpt for 23–24 December 2026.

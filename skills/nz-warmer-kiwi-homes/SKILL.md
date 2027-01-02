---
name: nz-warmer-kiwi-homes
description: "Retrieve EECA’s New Zealand Warmer Kiwi Homes insulation and heat pump grant rates, caps, qualification rules and exclusions. Includes community top-ups, access work, LED downlights and the wood and pellet burner change. No personal eligibility decision, address checks, approved product lists, cost estimates or applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Energy Efficiency and Conservation Authority"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.eeca.govt.nz/co-funding-and-support/products/warmer-kiwi-homes-programme/information/"
  thecolab.allowed_domains: "www.eeca.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Warmer Kiwi Homes grants

Retrieve the published insulation or heating rules from [EECA's programme information](https://www.eeca.govt.nz/co-funding-and-support/products/warmer-kiwi-homes-programme/information/).

```bash
python3 skills/nz-warmer-kiwi-homes/scripts/cli.py insulation --json
python3 skills/nz-warmer-kiwi-homes/scripts/cli.py heating --json
```

- Omit `--json` for text. `heater` and `"heat pump"` also select heating. Each result contains one section with the source items in order. Counts refer to these sections on one unpaged information page.
- Keep each percentage and NZD cap with its conditions. Include the qualification criteria and general considerations, especially location limits, exceptions and exclusions. For heating also report EECA's wood and pellet burner change. Preserve words like “may” and “up to”.
- The page gives no reliable update date. Retrieval is in UTC. Years in the criteria refer to the home. Confirm current details at the source. Never promise funding, calculate a payment, determine eligibility or collect an address.
- Keep the assessment conditions with access work, earthing repairs and insulation-related LED replacements. Community support depends on local availability. Report `skipped_count` and `issues` whenever `partial` is true.
- Excludes estimates, installers, applications and product lists. Use `nz-insulation-products` for the separate accepted insulation workbook.
- [EECA](https://www.eeca.govt.nz/co-funding-and-support/products/warmer-kiwi-homes-programme/information/) states all rights reserved. Attribute EECA. No open licence or commercial reuse grant is assumed. Check permission for reuse.

See [source notes](references/source-notes.md) for parsing and error behaviour.

EECA robots.txt excludes /search/ and /search-2/ and allows this grant page.

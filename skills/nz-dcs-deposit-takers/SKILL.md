---
name: nz-dcs-deposit-takers
description: "Search the Reserve Bank of New Zealand list of banks, credit unions and other deposit takers offering Depositor Compensation Scheme (DCS) protected deposits. Returns published names and provider links. No product coverage, eligibility or payout decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Reserve Bank of New Zealand"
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
  thecolab.source_url: "https://www.rbnz.govt.nz/regulation-and-supervision/cross-sector-oversight/registers-of-entities-we-regulate/deposit-takers-that-offer-dcs-protected-deposits"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ deposit takers offering protected deposits

Search the [Reserve Bank's DCS register](https://www.rbnz.govt.nz/regulation-and-supervision/cross-sector-oversight/registers-of-entities-we-regulate/deposit-takers-that-offer-dcs-protected-deposits).
A listing means the institution offers some protected deposits. It cannot
establish whether a particular account, balance or depositor is covered.

```bash
python3 skills/nz-dcs-deposit-takers/scripts/cli.py
python3 skills/nz-dcs-deposit-takers/scripts/cli.py --name BNZ --json
```

Omit `--name` for all rows or supply a case-insensitive fragment of the
listed name or provider link label. No match is an error. Leave coverage
unknown. Link labels and destinations come from RBNZ. The CLI never
visits them. Flag any `https: false` link as plain HTTP and refer readers
to the register instead.

Report the provider name, register URL, NZ last update (`meta.latest_data`)
and UTC retrieval time. One page contains all rows. `total` precedes
filtering and `returned` counts matches.

Credit © Reserve Bank of New Zealand as source and copyright owner.
[Terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use)
require accurate, non-misleading reuse. Third-party material needs
separate permission. Keep all automated RBNZ access within 120 requests
per hour and observe any lower limits. The CLI uses the required agent
format. For GPTBot, robots.txt disallows automated access to this path.
Check that your use is allowed. See [source notes](references/source-notes.md).

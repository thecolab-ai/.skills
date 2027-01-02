---
name: canterbury-lpg4u
description: "Read LPG4U starting prices in Canterbury, New Zealand for 45kg LPG delivery, 9kg swaps with delivery and cylinder rental, including GST and first-year payment conditions. Excludes variable surcharge amounts, address quotes, availability and orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "LPG4U"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://lpg4u.nz/our-services/gas-prices"
  thecolab.allowed_domains: "lpg4u.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# LPG4U Canterbury delivery and rental prices

Read the [bottle price FAQ](https://lpg4u.nz/our-services/gas-prices)
together with the [supply terms](https://lpg4u.nz/terms-conditions).
Run from this skill directory.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --json
```

- Report delivery and swap **starting prices** in NZD including GST.
  Prices vary by delivery zone. The 9kg swap requires a 45kg delivery.
  The delivery row identifies the Christchurch metropolitan starting rate.
  Include any urgent delivery conditions separately from standard delivery.
  Separate variable surcharges apply. Their amounts are unknown.
  Never quote the starting price as a bill or promise availability.
- Show 45kg cylinder rental separately. Clause 2.5 requires annual
  payment in advance for the first 12 months. The monthly option starts
  after that. An individually agreed rate can differ. Clause 6.2 allows
  fees to change. Retain the stated return and refund conditions. The
  first-year restriction and later pro rata refund have different scopes.
- Cite both sources, the UTC retrieval time, bottle pricing start
  (`latest_data`), stated end month and surcharge start. No precise
  publication or rental effective date is given. Include any partial
  warning and name the skipped charges. From the start of the named
  end month, describe the rates as published figures of uncertain currency.

© LPG4U. The linked terms govern supply and payment. No open licence
or commercial reuse grant was identified. Check permission before reuse.
For GPTBot, [robots.txt](https://lpg4u.nz/robots.txt) disallows automated
access to this path. Check that your use is allowed.

See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
with Python for offline checks or `scripts/smoke_test.py` for live checks.

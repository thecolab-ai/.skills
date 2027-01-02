---
name: bunbury-water-charges
description: "Look up current Aqwest water prices in Bunbury, Western Australia by charge type. Covers residential consumption bands, non-residential use, supply by meter size, vacant land and fire service charges. Excludes bill calculations and connection fees."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.place: "bunbury"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Bunbury Water Corporation (Aqwest)"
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
  thecolab.source_url: "https://aqwest.com.au/your-water/fees-and-charges"
  thecolab.allowed_domains: "aqwest.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bunbury Water Charges

Use Python 3.10+ and network access from this directory. Omit the
filter for all three tables or specify consumption, supply or fire.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --charge consumption
python3 scripts/cli.py --charge supply --json
python3 scripts/cli.py --charge fire
```

- Attribute [Aqwest fees and charges](https://aqwest.com.au/your-water/fees-and-charges).
  Include the published financial year, UTC retrieval time, returned and
  total rows across these three tables and any partial or skipped rows.
  Include `band_warnings` for gaps, overlaps or reversed consumption bands.
  If a table is blank, `empty_tables` identifies the missing charges and
  `partial` is true. A selection with no verified charges exits 6.
- Preserve the exact bands, sizes, GST wording and prices in AUD.
  KL means kilolitre. [Aqwest explains annual supply charges and the
  1 July consumption reset](https://aqwest.com.au/your-water/accounts-billing/understand-your-bill).
  Dates use Bunbury time (AWST, UTC+8).
- This excludes new connections, bulk water, other service fees,
  concessions, account data and bill calculations. No inference about
  the rate applicable to an individual account.

[Aqwest terms, section 10](https://aqwest.com.au/terms-of-use) allow personal,
non-commercial educational and internal non-commercial use with attribution.
Commercial reuse generally requires prior written permission. MIT covers code.
See [source notes](references/source-notes.md), `scripts/provenance.py`,
`scripts/test_contract.py` and `scripts/smoke_test.py`.

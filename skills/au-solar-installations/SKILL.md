---
name: au-solar-installations
description: "Look up Australian solar PV and home battery installation counts by four-digit postcode from the Clean Energy Regulator. Use for monthly and cumulative Small-scale Renewable Energy Scheme installations with valid certificates. Excludes operational stock, capacity and power generation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Clean Energy Regulator"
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
  thecolab.source_url: "https://cer.gov.au/markets/reports-and-data/small-scale-installation-postcode-data"
  thecolab.allowed_domains: "cer.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Solar and battery installations by Australian postcode

Use Python 3.10+ and the standard library. Choose `solar` for solar PV or
`battery` for solar batteries under the Cheaper Home Batteries Program.
Pass the four-digit installation postcode, preserving leading zeros. Omit
`--month` for the latest published month.

```bash
python3 skills/au-solar-installations/scripts/cli.py solar 3029 --month 2026-10 --json
python3 skills/au-solar-installations/scripts/cli.py battery 0800
```

- Quote `month_installations` with its calendar month (YYYY-MM). Solar monthly
  data starts in January 2011 and batteries in July 2025.
- `total_installations` covers the **entire file** through `total_through`,
  even for earlier month queries. Solar totals include 2001–2010.
- Always include the [Clean Energy Regulator](https://cer.gov.au/markets/reports-and-data/small-scale-installation-postcode-data)
  reporting date (`meta.latest_data`) and coverage caveat. Valid small-scale
  technology certificates can be created up to 12 months after installation.
  Recent counts can rise. Replacements and upgrades count and superseded
  systems remain in the data. Avoid interpreting the figures as households or
  working systems. Missing postcodes mean unknown. See
  [source notes](references/source-notes.md) for completeness checks.

## Reuse and tests

Based on Clean Energy Regulator material licensed under a
[Creative Commons Attribution 4.0 licence](https://creativecommons.org/licenses/by/4.0/).
Results are filtered and reformatted. Fixtures are extracts. The [CER copyright
policy](https://cer.gov.au/about-us/our-policies/copyright) excludes branding,
artwork and third-party material. It prohibits displaying direct page copies
on other sites. When linking, credit CER, avoid implied endorsement, do not
use the website solely for commercial practices and observe the government
policy and public interest conditions.

From the skill folder run `python3 scripts/test_contract.py` offline and
`python3 scripts/smoke_test.py` for live checks. `scripts/provenance.py`
supplies the JSON envelopes.

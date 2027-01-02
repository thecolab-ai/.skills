---
name: au-grid-batteries
description: "Find Australian utility-scale battery storage projects by name, stage, state and in-service postcode in the Clean Energy Regulator snapshot. Read power in MW, storage in MWh and dates for in-service and committed batteries. Excludes household systems and live dispatch."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Clean Energy Regulator"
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
  thecolab.source_url: "https://cer.gov.au/markets/reports-and-data/utility-scale-battery-storage-data"
  thecolab.allowed_domains: "cer.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian grid batteries

Use the Clean Energy Regulator's [utility-scale battery snapshot](https://cer.gov.au/markets/reports-and-data/utility-scale-battery-storage-data)
with Python 3 and the standard library. Match a name fragment and a state
or territory name or abbreviation. Matching ignores case, accents, quotes
and dash style. Select `--stage in-service` or `--stage committed`.
A postcode selects only in-service batteries. For NT, `0822` also finds `822`.
Omit filters for both tables across Australia.

```bash
python3 skills/au-grid-batteries/scripts/cli.py --name Mortlake
python3 skills/au-grid-batteries/scripts/cli.py --postcode 0822
python3 skills/au-grid-batteries/scripts/cli.py --state SA --name Hornsdale --stage in-service --json
```

- Quote the reporting month. The page edit date may be later. CER
  covers projects of at least 5 MW and warns its public information
  may be incomplete or revised. A listed battery's current state of
  charge, availability and output are unknown.
- Keep project names and stages separate. Give power in MW and stored
  energy capacity in MWh. In-service records have a completion date
  and a postcode as printed. Some NT entries have three digits.
  Committed projects have a commitment month based on an investment
  decision or construction announcement. This is no completion estimate.
  Dates are calendar labels. Retrieval is UTC.
  See [source notes](references/source-notes.md).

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

CER robots.txt excludes search URLs. These lookups read published data directly.

Report partial coverage and identify skipped projects from `meta.skipped` and
`meta.skipped_rows` (stage, one-based row, name and reason).
An explicit empty array reports no listings for that stage with a warning. Missing tables and conflicting CSV sizes fail.

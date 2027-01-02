---
name: au-renewable-projects
description: "Search Australian large-scale renewable power projects by name, accreditation code, fuel, stage or state. Returns MW and dates for CER probable and committed projects and approvals in the reporting year only. Excludes earlier approvals and live generation."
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
  thecolab.source_url: "https://cer.gov.au/markets/reports-and-data/large-scale-renewable-energy-data"
  thecolab.allowed_domains: "cer.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian large-scale renewable projects

Read the Clean Energy Regulator's [monthly LRET tables](https://cer.gov.au/markets/reports-and-data/large-scale-renewable-energy-data)
using Python 3 and the standard library. Omit filters for all three lists.
Combine a name fragment, state or territory name or abbreviation,
exact fuel label and stage (`probable`, `committed` or `approved`).
Matching ignores case, accents, quotes and dash style. Use `--code`
for an exact accreditation code among this year's approvals.

```bash
python3 skills/au-renewable-projects/scripts/cli.py --name Kidston
python3 skills/au-renewable-projects/scripts/cli.py --code SRPXVCX9 --json
python3 skills/au-renewable-projects/scripts/cli.py --stage probable --state TAS --fuel wind --json
```

- Quote the reporting date, stage, capacity in MW, fuel and state.
  A probable project has a financing announcement or qualifying tender
  outcome. Committed means a final investment decision or announced
  construction start. These lists can change retrospectively.
- Approved covers only approvals since 1 January of the reporting
  year. Keep accreditation start and approval dates separate and retain
  station codes even for identical names. A null name means CER supplied a
  spreadsheet placeholder. Identify that station by code. A name search
  with possible unnamed matches reports partial coverage and lists their
  codes in `meta.unnamed_codes`. If no known name matches in that case,
  the search returns an error because coverage is uncertain. Report the
  national year-to-date `approved_count` and `approved_mw` separately
  from any filtered results. Absence cannot rule out a
  previous approval. Dates are calendar labels. Retrieval is UTC.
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
An explicit empty array reports no listings for that stage with a warning. Missing tables and conflicting CSV sizes fail. The approval count must match the source. If some capacities are unreadable, the known MW must still fit within the published total.

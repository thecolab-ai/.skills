---
name: au-power-station-emissions
description: "Look up annual electricity generation, scope 1 and scope 2 emissions, intensity and primary fuel by Australian power station, reporting entity, state, fuel or grid in the latest Clean Energy Regulator NGER facility table. Excludes real-time generation, corporate totals and grid averages."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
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
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://cer.gov.au/markets/reports-and-data/nger-reporting-data-and-registers"
  thecolab.allowed_domains: "cer.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian power station emissions

Read the latest designated generation facility table linked from the
[Clean Energy Regulator's NGER index](https://cer.gov.au/markets/reports-and-data/nger-reporting-data-and-registers).
Use Python 3 and the standard library.

```bash
python3 skills/au-power-station-emissions/scripts/cli.py --facility Bayswater
python3 skills/au-power-station-emissions/scripts/cli.py --state Queensland --fuel Solar --grid NEM --json
python3 skills/au-power-station-emissions/scripts/cli.py --state QLD --facility "Callide C" --json
python3 skills/au-power-station-emissions/scripts/cli.py --facility "Broken Hill Battery"
```

- Match facility and reporting entity (`--entity`) by name fragment, state or territory by full name or abbreviation, and `--fuel` and `--grid` by exact label. Matching ignores case, accents, quotes and dash style. Use `--grid Off-grid` for sites outside designated networks. Without filters, list all facility reports. All queries accept `--json`.
- Give the July–June financial year, information date, annual page URL, UTC retrieval time, facility, reporting entity and any source note. Keep reports separate. A name can recur under multiple entities, even with identical values. Some rows cover groups of facilities.
- Production is gross generation including own use. MWh and GJ are separate published values. `grid_connected` gives CER’s On or Off designation. Emissions are tonnes CO2-e. Intensity is CER's rounded scope 1 figure per gross MWh. Preserve 0.00 and reported zeros. Never infer zero emissions from rounded intensity or interpret a rate at zero production. Show partial coverage and unknown values.
- Coverage is limited to the regulator's designated generation facilities. Generation for own use or as a secondary activity is excluded. See [field and release notes](references/source-notes.md).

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

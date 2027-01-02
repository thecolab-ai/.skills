---
name: nz-workplace-exposure-standards
description: "Look up New Zealand workplace exposure standards (WES: 8-hour TWA, 15-minute STEL, ceiling, in ppm and mg/m³) and biological exposure indices (BEI) that WorkSafe publishes for a chemical, dust, fume or gas, by name, other name or CAS number. Use for questions such as the exposure limit for silica dust, wood dust, welding fume, carbon monoxide or acetone at work, or the blood lead index. Gives the notations (carcinogen, skin, sensitiser), notes and the edition in force. Does not assess a workplace, convert units, interpret air tests, or cover other countries' limits, prescribed asbestos rules, or safety data sheets."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "WorkSafe New Zealand"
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
  thecolab.source_url: "https://www.worksafe.govt.nz/topic-and-industry/monitoring/workplace-exposure-standards-and-biological-exposure-indices/"
  thecolab.allowed_domains: "www.worksafe.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WorkSafe workplace exposure standards

Run from the skill folder. Python 3.10+ standard library, no key. Add `--json` for machine-readable output.

```bash
python3 scripts/cli.py find 67-64-1 --json
python3 scripts/cli.py find crystalline silica --json
python3 scripts/cli.py find "wood dust" --limit 0
python3 scripts/cli.py find "white asbestos"
python3 scripts/cli.py names w --json
```

The CLI uses the substance search on WorkSafe's
[exposure standards pages](https://www.worksafe.govt.nz/topic-and-industry/monitoring/workplace-exposure-standards-and-biological-exposure-indices/),
then reads each matching substance's page.

- WorkSafe's search is fuzzy (67-64-1 gives 335 results). Only substances whose name, other name or CAS number really matches are
  returned. A CAS number must be exact, with its hyphens.
- Use New Zealand spelling: sulphur, aluminium, caesium.
- `--limit` defaults to 3 substances, because each is a page of its own. `meta.other_matches` names the rest.

## Reading the answer

- **Say that these are guidance values, not prescribed standards**, and that WorkSafe does not recommend that untrained people use
  them to assess risk. Do not say that a workplace is safe or unsafe.
- `wes_twa` is an average over an eight-hour day, `wes_stel` over 15 minutes, `wes_ceiling` must not be exceeded at any time. Each list holds
  the values as WorkSafe prints them, often once in ppm and once in mg/m³. An empty list means that none is published.
- **No value does not mean harmless.** Read `notes`: a standard may have been removed because no safe level could be set.
- **Give `notations` with the value**, such as "skin: Skin absorption." and "†: This is an interim WES or BEI".
- `(r)` is respirable dust. Some pages print a value without a unit, such as "0.004(r)". `remarks` says so. Do not add one: check the
  book at `meta.edition_pdf`.
- `year_adopted` is the year of that value. `latest_data` is the month from which the edition applies.
- With no match, offer `meta.nearest_names` as other substances, not as the answer.

Dates are New Zealand calendar dates. `retrieved_at` is UTC and `retrieved_at_nz` is New Zealand time.
Errors use exit codes 2 (input), 4 (blocked), 5 (unavailable) and 6 (source changed).

Terms: [WorkSafe copyright](https://www.worksafe.govt.nz/about-us/about-this-site/copyright/) allows free, accurate reproduction
with the source and copyright acknowledged. Credit WorkSafe New Zealand.

See [source notes](references/source-notes.md). Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`.

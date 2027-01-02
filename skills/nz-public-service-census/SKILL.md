---
name: nz-public-service-census
description: "Look up what New Zealand public servants said about working at their department in the 2025 Public Service Census staff survey: workload, stress, job and pay satisfaction, work-life balance, bullying and harassment, plans to leave, integrity and speaking up, innovation, AI use, te reo Māori and barriers to productivity. Covers each department and the Public Service as a whole, with 2021 results where published. Use for \"what share of Treasury staff say they are overloaded\", \"which departments have the happiest staff\" or \"bullying at Corrections staff survey\". These are survey answers, not measured performance. Not staff numbers, turnover or pay rates, teachers, police, nurses or councils, nor the population census."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Public Service Commission Te Kawa Mataaho"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.publicservice.govt.nz/data/public-service-census"
  thecolab.allowed_domains: "www.publicservice.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Public Service Census

What public servants said about their work, by department, in the Public Service Commission's staff survey. The latest survey
closed on 24 March 2025: 44,737 people took part. The one before was in 2021.

## Commands

```bash
python3 skills/nz-public-service-census/scripts/cli.py results workload --agency treasury --json
python3 skills/nz-public-service-census/scripts/cli.py results "job satisfaction" --agency all --year 2025 --find "very satisfied" --json
python3 skills/nz-public-service-census/scripts/cli.py results "integrity culture" --agency corrections --find "speak up"
python3 skills/nz-public-service-census/scripts/cli.py results "experienced bullying" --agency all
python3 skills/nz-public-service-census/scripts/cli.py results "by grouping"
python3 skills/nz-public-service-census/scripts/cli.py topics
```

- `topics` lists the 39 result files and what each covers. It reads 11 pages, so it takes some seconds.
- `results TOPIC` gives the answers on one topic. A topic is a name, part of one, or words it covers ("overloaded").
- Without `--agency` the answers are for the whole Public Service. `--agency all` lists every agency, highest first for
  each answer.
- `--year` keeps one survey. `--find` keeps questions or answers with those words.
- Unknown topics, agencies and years are errors, and the error lists the choices. All commands take `--json`.

## Answering

- **Say "of staff who answered", and give the survey year.** This is what people said, not measured performance.
- **A null is not evidence of zero.** Some zeros may represent withheld figures. The Commission does not explain
  them. The skill returns ambiguous zeros and blanks as null with a `missing` reason. Do not infer no bullying.
- Read `asked_of` when present: some questions went only to part of the staff, such as those who had been bullied.
- Where people could choose several answers, the shares do not add to 100%.
- Quote the question. Some wording changed between 2021 and 2025, and most topics have 2025 only.
- Small agencies swing widely: one person is over 1% at an agency of 60.
- `percent` is the published `proportion` times 100, to one decimal.
- For staff numbers use `nz-public-service-workforce`; for redundancy counts and pay costs use
  `nz-public-service-workforce-costs`.

## Terms

[CC BY 4.0](https://www.publicservice.govt.nz/terms-and-conditions-copyright). Credit the Public Service Commission Te Kawa
Mataaho.

## Resources

- `scripts/cli.py`, `scripts/census.py`, `scripts/psc.py`, `scripts/skillbase.py`, `scripts/test_contract.py`,
  `scripts/smoke_test.py`
- `references/source-notes.md`: files, column layouts, hidden numbers and checks

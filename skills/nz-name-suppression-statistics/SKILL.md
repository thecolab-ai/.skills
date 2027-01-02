---
name: nz-name-suppression-statistics
description: "How many people and charges get name suppression in New Zealand courts, by interim or final suppression, offence type, charge outcome, sentence, gender, ethnicity and age, for each year ended June since 2016. Use for questions such as how many people were granted name suppression last year, how often it is final, or how many sexual offence charges had suppression. Totals only: never names, cases or whether a particular person has suppression. Not for legal advice on applying or breaching, Youth Court cases, or victims' and witnesses' suppression."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Ministry of Justice, via Figure.NZ"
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
  thecolab.source_url: "https://figure.nz/table/INcMnYzWp2NDizH8"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ name suppression statistics

Yearly counts of people and finalised charges with name suppression, from the
Ministry of Justice's name suppression workbook. Python standard library only;
no key. Totals only: the source has nothing about any one person or case.

```bash
python3 skills/nz-name-suppression-statistics/scripts/cli.py people --json
python3 skills/nz-name-suppression-statistics/scripts/cli.py people --by offence --category assault --from 2020 --json
python3 skills/nz-name-suppression-statistics/scripts/cli.py people --by outcome --type "final only" --json
python3 skills/nz-name-suppression-statistics/scripts/cli.py people --by demographics --json
python3 skills/nz-name-suppression-statistics/scripts/cli.py charges --json
python3 skills/nz-name-suppression-statistics/scripts/cli.py charges --by offence --category "sexual offences" --json
```

- `people` counts people, `charges` counts finalised charges.
- `--by type` (the default) splits by suppression type: interim and final,
  interim only, final only, and the total. `charges --by type` also has the
  charges with no suppression, so the share of all charges can be read off.
- `--by` also takes `outcome`, `offence` and, for `people`, `sentence`
  (convicted people only) and `demographics`. These give the total of the
  suppression types unless `--type` names one, or `all`.
- `--category` keeps one offence, outcome, sentence, or group.
- A year is the year ended 30 June. Default is the latest; use `--year`, or
  `--from` and `--to`.

## Tell the user this

**The figures here can be a year behind.** On 30 December 2026 this source ended
at June 2025, while the Ministry had published figures to June 2026 on
15 September 2026. The Ministry's site does not allow automated collection, so
this skill does not read it. When `meta.warnings` says so, pass it on with the
Ministry's page: https://www.justice.govt.nz/justice-sector-policy/research-data/justice-statistics/data-tables/

## Read the figures correctly

- People are counted once a year, for their most serious finalised charge.
  Charges are counted each. Say which one you quote.
- The year is when the charge was finalised, not when suppression was ordered.
- Automatic suppression (for example, where naming would identify a victim) is
  included, so this is not a count of applications granted by a judge.
- Only suppression for the person charged is counted. Youth Court cases are
  outside every breakdown; `charges --by type` shows them on a line of their own.
- A person can be in more than one ethnic group, so ethnic groups add up to more
  than the total.
- `share_percent` is the Ministry's rounded share of the suppression type's
  total (of all finalised charges, for `charges --by type`). It can be `"<1"`.

## Answers

JSON is `{meta, results}`. `meta` has the table's address, the workbook address,
the release date, the end date of the data, the retrieval time (UTC), the
licence, and `warnings`. `edition_confirmed: false` with a warning means the
search on Figure.NZ could not settle which edition is newest. `partial: true`
with `skipped` means odd cells were left out. An unknown type, category or year
is an error (exit 2) that lists the choices.

Each run makes two requests, five seconds apart (the site's crawl delay).

Credit "Ministry of Justice, via Figure.NZ" (CC BY 4.0). See
[references/source-notes.md](references/source-notes.md) for the source and its
limits. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`.

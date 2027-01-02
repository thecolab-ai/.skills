---
name: nz-refugee-claims
description: "New Zealand refugee and protection (asylum) claims: how many people claimed, how many claims were decided, approved or declined, and the approval rate Immigration New Zealand publishes, for each year ended June since 2016, plus claims and approvals by nationality. Use for questions such as how many asylum claims NZ received last year, the refugee approval rate, or which nationalities claim most. Not for quota refugees or where they settle, family sponsorship queues (nz-refugee-family-support-queue), individual cases, processing times or immigration advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Immigration New Zealand, via Figure.NZ"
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
  thecolab.source_url: "https://figure.nz/table/tFcbPdhfrCfVpfdN"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ refugee and protection claims

Official yearly counts of claims made inside New Zealand (asylum claims), the
decisions on them and the approval rate, from Immigration New Zealand's Refugee
and Protection Statistics Pack. Python standard library only; no key.

```bash
python3 skills/nz-refugee-claims/scripts/cli.py claims --json
python3 skills/nz-refugee-claims/scripts/cli.py claims --from 2022 --json
python3 skills/nz-refugee-claims/scripts/cli.py nationality --kind claims --json
python3 skills/nz-refugee-claims/scripts/cli.py nationality --kind approved --nationality China --from 2020 --json
```

- `claims` gives claims, decisions, declined, approved and the approval rate.
  Default is the latest year; use `--year`, or `--from` and `--to`.
- `nationality` gives claims (`--kind claims`) or approvals (`--kind approved`)
  by nationality, largest first. `--nationality` takes one name.
- A year is the year ended 30 June: 2026 means July 2025 to June 2026.
  `2025/26` works too.

## Read the figures correctly

- The approval rate is the published one, not worked out here. It is a share of
  the year's **decisions**, not of the year's claims: many claims are decided in
  a later year. Do not divide approvals by claims.
- `Declined` includes withdrawals, as the source says.
- Nationalities with fewer than five in a year are not published; they are
  counted under `Other`. Those come back with `value: null` and a note, never 0.
  So does a nationality with claims that never had five approvals in a year.
- Claims are made in New Zealand. They are not the refugee quota and not the
  Refugee Family Support Category.

## Answers

JSON is `{meta, results}`. `meta` has the table's address, the workbook address,
the release month, the end date of the data, the retrieval time (UTC), the
licence, and `warnings`. `edition_confirmed: false` with a warning means the
search on Figure.NZ could not settle which edition is newest. `partial: true`
with `skipped` means odd cells were left out. An unknown nationality or a year
that is not published is an error (exit 2) that lists the choices.

Each run makes two requests, five seconds apart (the site's crawl delay).

Credit "Immigration New Zealand, via Figure.NZ" (CC BY 4.0). See
[references/source-notes.md](references/source-notes.md) for the source and its
limits. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`.

---
name: nz-refugee-family-support-queue
description: "How many people are waiting under New Zealand's Refugee Family Support Category, which lets former refugees sponsor family: undecided registrations and residence applications by tier on one published date, plus invitations to apply, residence visas granted and arrivals by nationality for each year ended June since 2016. Use for questions such as how long the refugee family reunification queue is or how many Tier Two families were invited. Not for waiting times, whether or when someone will be invited, asylum claims (nz-refugee-claims), the refugee quota, or immigration advice."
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
  thecolab.source_url: "https://figure.nz/table/AlKLBJqU2Y5YHSlJ"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Refugee Family Support Category queue

Published counts for the Refugee Family Support Category, from Immigration New
Zealand's Refugee and Protection Statistics Pack. Python standard library only;
no key.

```bash
python3 skills/nz-refugee-family-support-queue/scripts/cli.py queue --json
python3 skills/nz-refugee-family-support-queue/scripts/cli.py activity --json
python3 skills/nz-refugee-family-support-queue/scripts/cli.py activity --step invited --tier two --from 2020 --json
python3 skills/nz-refugee-family-support-queue/scripts/cli.py arrivals --json
python3 skills/nz-refugee-family-support-queue/scripts/cli.py arrivals --nationality Afghanistan --from 2016 --json
```

- `queue` gives what was undecided on the pack's date: registrations, and
  residence visa applications, for Tier One, Tier Two and both.
- `activity` gives, by tier and year, invitations to apply issued
  (`--step invited`) and residence visas granted (`--step granted`).
- `arrivals` gives people who arrived in New Zealand, by nationality.
- A year is the year ended 30 June: 2026 means July 2025 to June 2026. Default
  is the latest; use `--year`, or `--from` and `--to`.

## Read the figures correctly

- `queue` is a **snapshot on one date** (`as_at`), not today's number and not a
  waiting time. Do not turn it into one, for example by dividing by invitations:
  invitations stop and start.
- The two stages are counted apart: a family first **registers**, and may **apply
  for residence** once invited. Say which one you quote.
- `cases` are registrations or applications; `people` are everyone in them.
- Invited, granted and arrived are separate events that can fall in different
  years. They are not stages of one group.
- 0 in `activity` is a published zero. In `arrivals`, a nationality with fewer than five in a
  year is not published; it is counted under `Other`. Those come back as
  `value: null` with a note, never 0.

For how the tiers work and who may sponsor, send the user to Immigration New
Zealand: https://www.immigration.govt.nz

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

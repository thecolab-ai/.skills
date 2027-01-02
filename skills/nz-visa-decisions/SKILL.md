---
name: nz-visa-decisions
description: "Look up how many New Zealand work, student and residence visa applications were approved or declined in each calendar year from 2016, by nationality, visa category (substream) and work visa type such as Accredited Employer or a Working Holiday scheme. Immigration New Zealand counts of applications, not people. No visitor visas, processing times, fees, eligibility, refugee claims, single applications or approval advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Immigration New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://figure.nz/table/AbXsa5O2L8PtY53s"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Visa applications approved and declined

Reads Immigration New Zealand's yearly counts of decided work, student and residence visa
applications from ten tables republished by
[Figure.NZ](https://figure.nz/table/AbXsa5O2L8PtY53s). The question decides which table is used.

Run from this directory:

```bash
python3 scripts/cli.py figures --visa student --nationality India
python3 scripts/cli.py figures --visa student --nationality India --substream "Fee Paying" --from 2020 --json
python3 scripts/cli.py figures --visa work --criteria "Accredited Employer"
python3 scripts/cli.py figures --visa residence --nationality all --decision declined --limit 10
python3 scripts/cli.py figures --visa residence --nationality Tonga --stream all
python3 scripts/cli.py options --visa work --of criteria --json
```

## Reading the answer

- Without `--year`, the latest calendar year. Use `--year YYYY`, or `--from` and `--to`.
- `--nationality all` lists every nationality, largest first. A plain name must match exactly.
- `--substream` is the visa category; `--criteria` (work only) is the exact visa type, such as
  "Accredited Employer" (the AEWV) or "France Working Holiday Scheme"; `--stream` is for residence only.
- Not every combination is published. `--criteria` cannot be combined with `--nationality`, nor can
  residence `--substream`. The CLI says so instead of guessing.
- **Applications, not people,** and only decided ones: no withdrawn or waiting applications.
- Counts are randomly rounded to a multiple of 3. 0 can mean a very small number.

## What to tell the person

- Give the period, the unit, the publisher and the `source_url`, and say when it was retrieved.
- Pass on every entry in `meta.warnings`: a saved copy, a possibly newer edition, or old figures.
- If `meta.partial` is true, `partial_reasons` says what is missing. Say so.
- **No rows is not zero.** It means that the source prints nothing for that combination.
- The tables print no approval rate and no overall total. Do not add up categories and present the
  result as an official total.
- For visa rules, fees, processing times or a person's own case, send people to immigration.govt.nz.
- **Exit 5 with HTTP 503** means the site is asking for a pause: it answers 503 to downloads
  that come too close together. The CLI waits 20 seconds and tries again, twice at most. After that, try
  again in a minute. Never report it as "no figures".

## Source and terms

- Immigration New Zealand figures, republished by [Figure.NZ](https://figure.nz/table/AbXsa5O2L8PtY53s) under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit both, as
  [Figure.NZ's terms](https://figure.nz/get-involved/our-terms) ask.
- `robots.txt` asks for five seconds between requests. The CLI keeps to that, also between
  runs, and saves each download for 24 hours. Do not loop over it to work around the wait.

See [source notes](references/source-notes.md). `scripts/test_contract.py` checks the
skill offline and `scripts/smoke_test.py` adds one live question.

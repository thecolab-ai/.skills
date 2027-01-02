---
name: nz-local-business-openings-closures
description: "Look up how many business locations opened or closed in a New Zealand district, city, region or the whole country each year from 2001, by industry such as retail, construction or cafes and restaurants, and how many employees they had. Stats NZ business births and deaths, years ended February. No names of businesses, reasons, liquidations or insolvencies, how many businesses exist now, suburbs or towns, or figures by month."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "business"
  thecolab.source_owner: "Stats NZ"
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
  thecolab.source_url: "https://figure.nz/table/EnyQ08QUJe57D9zc"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Business openings and closures by district

Reads Stats NZ's yearly "births and deaths of geographic units" from two tables republished by Figure.NZ:
[districts and cities](https://figure.nz/table/EnyQ08QUJe57D9zc) and
[regions](https://figure.nz/table/OWBRpnm0Fj6WD6Yn).

Run from this directory:

```bash
python3 scripts/cli.py figures --area Timaru
python3 scripts/cli.py figures --area Timaru --industry all --event closures --json
python3 scripts/cli.py figures --region Canterbury --industry construction --from 2015
python3 scripts/cli.py figures --area Christchurch --measure employees
python3 scripts/cli.py options --json
python3 scripts/cli.py options --regions
```

## Reading the answer

- Without `--area` or `--region`: New Zealand. Without `--year`: the latest year. Without `--industry`:
  all industries together.
- **A year is the year ended February.** "2025" is March 2024 to February 2025.
- `--area` is a district or city; `--region` is a region. Some names are both: Waikato District is a
  small part of the Waikato Region. "Auckland" is all of Auckland in both.
- `Birth` is an opening and `Death` a closure. They are **locations, not companies**.
- `--measure employees` is the number of staff at the locations that opened or closed.
- A 0 is printed by the source, though counts are rounded. An industry with no line, such as mining in
  Timaru, has no published figure: do not call it zero.

## What to tell the person

- Give the period, the unit, the publisher and the `source_url`, and say when it was retrieved.
- Pass on every entry in `meta.warnings`: a saved copy, a possibly newer edition, or old figures.
- If `meta.partial` is true, `partial_reasons` says what is missing. Say so.
- **No rows is not zero.** It means that the source prints nothing for that combination.
- A closure is not proof that a business failed, and openings less closures is not business health.
- Say that recent years are provisional and that one industry in one district is a rough figure.
- **Exit 5 with HTTP 503** means the site is asking for a pause: it answers 503 to downloads
  that come too close together. The CLI waits 20 seconds and tries again, twice at most. After that, try
  again in a minute. Never report it as "no figures". The district file is 15 MB, so the first question of the day takes some seconds.

## Source and terms

- Stats NZ figures, republished by [Figure.NZ](https://figure.nz/table/EnyQ08QUJe57D9zc) under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit both, as
  [Figure.NZ's terms](https://figure.nz/get-involved/our-terms) ask.
- `robots.txt` asks for five seconds between requests. The CLI keeps to that, also between
  runs, and saves each download for 24 hours. Do not loop over it to work around the wait.

See [source notes](references/source-notes.md). `scripts/test_contract.py` checks the
skill offline and `scripts/smoke_test.py` adds one live question.

---
name: nz-gambling-expenditure
description: "Look up how much New Zealanders lose on gambling each financial year from 2011, in total and for pokies (gaming machines outside casinos), Lotto and other NZ Lotteries games, the TAB and casinos, plus turnover and prizes paid. Department of Internal Affairs figures in NZD millions. National only. No figures by district, venue, society or casino, no quarterly pokie data, odds, online overseas gambling or harm statistics."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Department of Internal Affairs"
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
  thecolab.source_url: "https://figure.nz/table/sDPYkBevnoh0ZIrF"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# What New Zealanders lose on gambling

Reads the Department of Internal Affairs' yearly gambling statistics from the table republished by
[Figure.NZ](https://figure.nz/table/sDPYkBevnoh0ZIrF).

Run from this directory:

```bash
python3 scripts/cli.py figures
python3 scripts/cli.py figures --type pokies --from 2015 --json
python3 scripts/cli.py figures --type lotto --measure all
python3 scripts/cli.py figures --type tab --measure dividends --year 2024
python3 scripts/cli.py options --json
```

## Reading the answer

- With no options: money lost (`Expenditure`) by type of gambling for the latest financial year.
- `--type` takes pokies, lotto, tab, casinos or total. "Pokies" are machines in pubs and clubs;
  machines inside casinos are counted under casinos.
- **Expenditure is what gamblers lost.** Turnover counts the same dollar each time it is bet again,
  so it is far larger. Never call turnover "spending".
- Values are **NZD millions**, in dollars of the day: 2,708.13 is about $2.7 billion.
- Casinos and the total have expenditure only. TAB prizes are published as "dividends".

## What to tell the person

- Give the period, the unit, the publisher and the `source_url`, and say when it was retrieved.
- Pass on every entry in `meta.warnings`: a saved copy, a possibly newer edition, or old figures.
- If `meta.partial` is true, `partial_reasons` says what is missing. Say so.
- **No rows is not zero.** It means that the source prints nothing for that combination.
- Say which financial year it is. Comparing years does not take account of inflation or population.
- Operators revise earlier years, so a figure can differ from an older report.
- If someone is worried about gambling, the free Gambling Helpline is 0800 654 655.
- **Exit 5 with HTTP 503** means the site is asking for a pause: it answers 503 to downloads
  that come too close together. The CLI waits 20 seconds and tries again, twice at most. After that, try
  again in a minute. Never report it as "no figures".

## Source and terms

- Department of Internal Affairs figures, republished by [Figure.NZ](https://figure.nz/table/sDPYkBevnoh0ZIrF) under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit both, as
  [Figure.NZ's terms](https://figure.nz/get-involved/our-terms) ask.
- `robots.txt` asks for five seconds between requests. The CLI keeps to that, also between
  runs, and saves each download for 24 hours. Do not loop over it to work around the wait.

See [source notes](references/source-notes.md). `scripts/test_contract.py` checks the
skill offline and `scripts/smoke_test.py` adds one live question.

---
name: nz-sentencing-by-offence
description: "Look up what sentences adults convicted of an offence got in New Zealand courts in the latest year: how many people got prison, home detention, community work, supervision or a fine for theft, burglary, assault, drink driving, drugs, fraud and other offences, or their age group and gender. Stats NZ yearly counts of people. No earlier years, sentence lengths, maximum penalties, likely sentence in a case, single courts or judges, named people, or crimes reported to police."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "justice"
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
  thecolab.source_url: "https://figure.nz/table/H1VoRYQpm4kKVU7S"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sentences by offence

Reads Stats NZ's yearly counts of adults convicted in court, from the chart pages of a table
republished by [Figure.NZ](https://figure.nz/table/H1VoRYQpm4kKVU7S).

Run from this directory:

```bash
python3 scripts/cli.py sentences theft
python3 scripts/cli.py sentences "drink driving" --json
python3 scripts/cli.py sentences burglary --by age
python3 scripts/cli.py sentences "all offences"
python3 scripts/cli.py offences
python3 scripts/cli.py offences --find assault --json
```

## Reading the answer

- `sentences` takes one offence and gives the number of people for each kind of sentence, or with
  `--by age` for each age group and gender. `offences` lists the 64 names that work.
  A few have only one of the two: murder, for example, has figures by age group only.
- **Latest calendar year only**, 2025 when checked. There is no `--year`. For earlier years give the
  person the link to the full table (`download_url`, a 54 MB CSV from 1989).
- **People, not charges or crimes.** A person is counted once a year, under the offence with their most
  severe sentence. Someone sent to prison and also fined counts under imprisonment only.
- `people_in_all` is the rows added up by the CLI. It equals the total in the full table.
- `--by age` and "all offences" leave out people whose gender or age is not recorded, and
  organisations, so no total is given there.
- A kind of sentence that is not listed has no figure on the page. Do not call it zero.

## What to tell the person

- Give the period, the unit, the publisher and the `source_url`, and say when it was retrieved.
- Pass on every entry in `meta.warnings`: a saved copy, a possibly newer edition, or old figures.
- If `meta.partial` is true, `partial_reasons` says what is missing. Say so.
- **No rows is not zero.** It means that the source prints nothing for that combination.
- Never use the counts to say what sentence a person will get, or as the odds of prison. For a case of their
  own, they need a lawyer or Community Law.
- "Imprisonment sentences" includes life imprisonment and preventive detention. "Other" includes
  disqualification from driving and orders to come up for sentence if called upon.
- For national sentence totals for other years, charges or youth justice, use `justice-data-nz`.
- **Exit 5 with HTTP 503** means the site is asking for a pause: it answers 503 to downloads
  that come too close together. The CLI waits 20 seconds and tries again, twice at most. After that, try
  again in a minute. Never report it as "no figures".

## Source and terms

- Stats NZ figures, republished by [Figure.NZ](https://figure.nz/table/H1VoRYQpm4kKVU7S) under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit both, as
  [Figure.NZ's terms](https://figure.nz/get-involved/our-terms) ask.
- `robots.txt` asks for five seconds between requests. The CLI keeps to that, also between
  runs, and saves each download for 24 hours. Do not loop over it to work around the wait.

See [source notes](references/source-notes.md). `scripts/test_contract.py` checks the
skill offline and `scripts/smoke_test.py` adds one live question.

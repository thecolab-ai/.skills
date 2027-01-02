---
name: nz-mental-health-service-activity
description: "Look up how many people New Zealand's specialist mental health and addiction services saw each year from 2013, with contacts and bed nights, by team type such as inpatient, community, eating disorder, maternal, forensic, or alcohol and drug, and by district or NGO provider. Health New Zealand national counts for years ended June. No GP care, waiting times, free beds, single districts or hospitals, suicide or seclusion figures, or help finding a service."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Health New Zealand"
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
  thecolab.source_url: "https://figure.nz/table/fjhmwpPZFx1fkAp5"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Mental health and addiction service activity

Reads Health New Zealand's yearly figures for specialist mental health and addiction services from the
table republished by [Figure.NZ](https://figure.nz/table/fjhmwpPZFx1fkAp5).

Run from this directory:

```bash
python3 scripts/cli.py figures
python3 scripts/cli.py figures --team inpatient --measure "bed nights" --from 2015 --json
python3 scripts/cli.py figures --team all --measure people
python3 scripts/cli.py figures --team residential --provider ngo
python3 scripts/cli.py options --json
```

## Reading the answer

- With no options: people seen, contacts and bed nights of all teams for the latest year ended 30 June.
- `--measure` takes people, "people face to face", contacts, "contacts face to face" or "bed nights".
- `--team` takes a team type, or `all`. `--provider` is `dhb` (district services, as labelled at the
  source) or `ngo`. It is a kind of provider: no single district, hospital or organisation is named.
- **Do not add up teams.** One person can be seen by several, so use the published total.
- Bed nights are also reported by teams other than inpatient ones, mostly residential teams.

## What to tell the person

- Give the period, the unit, the publisher and the `source_url`, and say when it was retrieved.
- Pass on every entry in `meta.warnings`: a saved copy, a possibly newer edition, or old figures.
- If `meta.partial` is true, `partial_reasons` says what is missing. Say so.
- **No rows is not zero.** It means that the source prints nothing for that combination.
- Specialist services only: no GP care. Older people's services are incomplete, and 2019/20 reporting was
  disrupted. `provider_notes` has the provider's own words.
- A rise can come from more organisations reporting. The figures do not measure how common illness is.
- For seclusion, restraint and inspections use the `mental-health-data-nz` skill. If the person
  needs support now, they can call or text 1737 at any time, or 111 in an emergency.
- **Exit 5 with HTTP 503** means the site is asking for a pause: it answers 503 to downloads
  that come too close together. The CLI waits 20 seconds and tries again, twice at most. After that, try
  again in a minute. Never report it as "no figures".

## Source and terms

- Health New Zealand | Te Whatu Ora figures, republished by [Figure.NZ](https://figure.nz/table/fjhmwpPZFx1fkAp5) under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit both, as
  [Figure.NZ's terms](https://figure.nz/get-involved/our-terms) ask.
- `robots.txt` asks for five seconds between requests. The CLI keeps to that, also between
  runs, and saves each download for 24 hours. Do not loop over it to work around the wait.

See [source notes](references/source-notes.md). `scripts/test_contract.py` checks the
skill offline and `scripts/smoke_test.py` adds one live question.

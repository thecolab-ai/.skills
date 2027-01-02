---
name: nz-number-porting-times
description: "Official New Zealand time limits for moving (porting) a mobile or landline number to another phone company: how long the old provider has to answer, how long the switch may take, how much notice is needed, and whether Saturdays, evenings and public holidays count, from the Commerce Commission's number portability terms in force now. Returns each limit by step and port type, the definitions and rule text, and the decision's start and end dates. Use for 'how long can a mobile number port take in NZ', 'does Saturday count as a business day for porting', 'can I keep my landline number when I change provider'. Not the progress of your own transfer, phone unlocking, faults or who owns a number."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Commerce Commission"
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
  thecolab.source_url: "https://www.comcom.govt.nz/regulated-industries/telecommunications/regulated-services/copper-services/local-and-mobile-number-portability/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ number porting times

The official time limits for moving a mobile or landline number between New Zealand phone companies. They come from the Commerce
Commission's number portability terms, read from the latest linked PDF (cached for 24 hours). No key. Standard library only.

```bash
python3 skills/nz-number-porting-times/scripts/cli.py times --type simple-mobile
python3 skills/nz-number-porting-times/scripts/cli.py times --stage request --json
python3 skills/nz-number-porting-times/scripts/cli.py steps --stage activation --type simple-landline
python3 skills/nz-number-porting-times/scripts/cli.py rules "business day"
python3 skills/nz-number-porting-times/scripts/cli.py rules "after hours"
python3 skills/nz-number-porting-times/scripts/cli.py rules --paragraph 34 --json
python3 skills/nz-number-porting-times/scripts/cli.py decision
```

- `times`: the main table for each part of a transfer. Start here.
- `steps`: the service level for each company involved.
- `rules`: definitions and numbered paragraphs that hold every word given, as published.
- `decision`: which determination applies, from when until when, and its documents.

## Reading the answer

- **Type.** `simple-mobile` and `simple-landline` are the usual one-customer transfers. `complex` is a group of numbers that both companies agree
  to treat that way.
- **Stages.** `request`: the old provider answers and the request is approved. `activation`: the switch itself, once the new provider
  starts it. `change`, `withdrawal`, `expiry` and `relinquishment` are for transfers that change, stop or lapse, and numbers given up.
- **Working time is not clock time.** Working hours and minutes run only from 8.00am to 6.00pm on Business Days. A request sent at 7pm counts
  from 8.00am on the next Business Day (paragraph 34).
- **Saturdays count** as Business Days. For Sundays and public holidays quote `rules "business day"`: it points to the "working day" definition in section 5
  of the Telecommunications Act 2001, with exceptions, and this skill does not hold the Act.
- **Give one limit per step.** Do not add steps together or work out a finishing time. A customer may also ask for a later date (`RFS Notice`).
- **The terms disagree with themselves** on simple mobile switches: 30 working minutes for the new provider in one table, one working hour in
  another. `meta.warnings` says so. Quote both.
- `meta.abbreviations` explains LSP, GSP and the like. `page` is the PDF page.
- `meta.complete` is false when a row, stage or numbered paragraph could not be read or `--limit` cut the list.

## Limits

- These are duties between phone companies, not a promise to the customer. A company may be faster, or may query or refuse a request (`rules reject`).
- Not for the progress of one transfer: ask the new provider. Not for unlocking a phone or finding who holds a number.
- `nz-comcom` finds other Commerce Commission decisions.
- This is not legal advice. [CC BY 4.0](https://www.comcom.govt.nz/using-our-website/copyright/) excludes identified third-party material. Credit the Commerce Commission.

Exit codes: 2 unknown word, type or paragraph, 4 blocked, 5 source down, 6 source changed.
See [references/source-notes.md](references/source-notes.md). Check with
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).

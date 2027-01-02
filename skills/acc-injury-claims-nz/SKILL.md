---
name: acc-injury-claims-nz
description: "Count ACC injury claims in New Zealand and what ACC paid on them, by sport, cause, injury type, body site, age, gender, ethnicity, region, council area or industry. Covers all injuries, sport, falls, road, work and concussion. Use for how many rugby or netball claims, what falls cost ACC, or claim trends by year. Not for an individual's claim, cover or entitlement questions, or claims by employer."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data; data.govt.nz blocks some networks outside New Zealand"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Accident Compensation Corporation (ACC)"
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
  thecolab.source_url: "https://catalogue.data.govt.nz/dataset/acc-general-claims-data-update"
  thecolab.allowed_domains: "catalogue.data.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACC injury claims and costs

Reads the six workbooks ACC publishes on data.govt.nz each year, using `scripts/cli.py`.

```bash
python3 scripts/cli.py sport netball
python3 scripts/cli.py claims --topic falls
python3 scripts/cli.py costs --topic falls --year latest
python3 scripts/cli.py claims --by cause --row puncture
python3 scripts/cli.py claims --topic sport --by sport --year latest
python3 scripts/cli.py claims --topic work --by industry --across age
python3 scripts/cli.py tables --topic motor
python3 scripts/cli.py datasets --json
```

- `--topic`: `general` (all injuries, the default), `sport`, `falls`, `motor`, `work`, `concussion`. Topics overlap, so never add them together.
- `claims` counts new claims, or active ones with `--measure active`. `costs` gives what ACC paid on active claims.
- With no `--by`, you get a total for each year. `--by` splits by one thing, `--across` by a second. `tables` lists the pairs ACC publishes.
- `--row` and `--column` keep one item. If two tables fit, the error lists numbers to use with `--table`.
- Every command takes `--json`.

## Reading the answer

- Years are ACC financial years, 1 July to 30 June. Splits other than by year cover the newest year only.
- **New claims** were lodged in the year. **Active claims** had a payment in the year, so they include older injuries. Don't divide costs by new claims.
- Values are **counts** of claims or **dollars** excluding GST. Neither is a rate: a sport with more claims may just have more players.
- A `null` value is never a zero. `status` says whether ACC suppressed it (`<4` or `..`) or left it blank. Don't work it out from other figures.
- Someone with more than one ethnicity is counted once in each.
- Claims managed by accredited employers, and bulk payments to public hospitals for acute care, are not included.
- **Left out:** ACC's sport costs split across regions. From Hawke's Bay on, its region headings are one place out. `costs --topic sport --by region` uses a different ACC table with the right names.

## Source and terms

Each run looks up the dataset, then downloads one workbook (two requests). `datasets` makes one.
Licence: Creative Commons Attribution 3.0 New Zealand on all six datasets; credit ACC.
robots.txt on catalogue.data.govt.nz disallows automated access to `/api/`, which this skill uses for the lookup; check that your use is allowed.
If you get a `blocked` error, data.govt.nz is refusing your network. Say so; don't answer from memory.

`references/source-notes.md` covers the workbooks, the region fault and error codes. Run `scripts/test_contract.py` for the offline checks and `scripts/smoke_test.py` for a live one.

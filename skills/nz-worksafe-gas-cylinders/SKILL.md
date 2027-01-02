---
name: nz-worksafe-gas-cylinders
description: "Look up New Zealand gas cylinder approvals in WorkSafe's records: a LAB number stamped on an LPG, scuba, CO2, oxygen or welding cylinder, special (SP) cylinders by serial number, approved LPG cylinder valves and regulators (CYF numbers), recognised or withdrawn cylinder inspection agencies, and which cylinder design standards (AS, ISO, DOT, BS EN) are approved or withdrawn. Use to check whether a cylinder is withdrawn, must not be filled, or can be imported. Does not cover UN cylinders (no record exists), whether one cylinder is in test, where to get it tested, gas prices or bottle swaps."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "WorkSafe New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.worksafe.govt.nz/tools-registers-resources/registers/records-of-cylinders-fittings-and-containers-for-gases-under-pressure/"
  thecolab.allowed_domains: "www.worksafe.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WorkSafe gas cylinder records

Run from the skill folder. Python 3.10+ standard library, no key. Add `--json` for machine-readable output.

```bash
python3 scripts/cli.py cylinder LAB5488SP --json
python3 scripts/cli.py cylinder "LAB 143a"
python3 scripts/cli.py cylinders AA345611 --register special --json
python3 scripts/cli.py cylinders luxfer scuba --register standard --limit 5
python3 scripts/cli.py fittings cavagna regulator --json
python3 scripts/cli.py agencies "bureau veritas" --state active
python3 scripts/cli.py standards "ISO 9809" --json
python3 scripts/cli.py standards --list withdrawn --limit 0
```

The CLI finds the present files on WorkSafe's
[records page](https://www.worksafe.govt.nz/tools-registers-resources/registers/records-of-cylinders-fittings-and-containers-for-gases-under-pressure/)
and reads them live.

- `cylinder` needs the exact LAB number, with its letter or `SP`. `LAB1234` and `LAB1234SP` are different approvals.
  WorkSafe also prints `LAS7663SP`. Use the printed prefix and do not assume `LAB7663SP` means the same thing.
- `cylinders` searches maker, country, standard, gas, agency, serial number, conditions and comments. All words must match.
- `--limit` defaults to 10. Use `--limit 0` for all. Check `meta.truncated`.

## Reading the answer

- **Give `marking`, `comments` and both conditions first.** They hold the safety text, such as "WITHDRAWN 31/10/2017", "Must not
  be filled or tested." and "No imports to this LAB number are permitted from 1 September 2010". Quote them exactly.
- **No record does not mean unapproved.** UN cylinders have no record. A record does not show that one cylinder is in test or
  safe. Send people to an authorised cylinder test station.
- One SP number can cover several entries. Match the serial number, maker and manufacture date.
- `meta.other_approvals_with_the_same_digits` helps when a letter is missing. Do not assume one of them is right.
- `meta.entries_that_mention_this_number` are other records whose comments name the number.
- Each file has its own date in `meta.files`. The special record is dated March 2025 and the standards lists were last saved in
  February 2024, so say how old the answer is.
- Units are as published. A number with no unit had none. WorkSafe does not explain the codes (S, WS, Al) or `expiry_date`.
- `data_notes` names cells whose content is not usable, such as a placeholder date. "Not available" and "Not recorded" are
  WorkSafe's words.
- Standards: `withdrawn` means not for new cylinders. Read `meta.register_notes` for what it means for existing ones.
- The names of test certifiers are left out.

Dates are New Zealand calendar dates. `retrieved_at` is UTC and `retrieved_at_nz` is New Zealand time.
Errors use exit codes 2 (input), 4 (blocked), 5 (unavailable) and 6 (source changed).

Terms: [WorkSafe copyright](https://www.worksafe.govt.nz/about-us/about-this-site/copyright/) allows free, accurate reproduction
with the source and copyright acknowledged. Credit WorkSafe New Zealand.

See [source notes](references/source-notes.md). Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`.

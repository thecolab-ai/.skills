---
name: nz-citizenship-grants
description: "Count people granted New Zealand citizenship each year since 1949, in total or by country of birth, from Department of Internal Affairs figures. Use for how many people born in India, the UK, Samoa or another country became New Zealand citizens last year, how that changed, and which countries of birth had most new citizens. Not for citizenship by descent, applications, refusals, waiting times, how to apply, previous nationality, visas, residence or migration."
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
  thecolab.source_url: "https://figure.nz/table/tynV0S5RiKdKWke8"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand citizenship grants by country of birth

People granted citizenship in each calendar year from 1949, read with `scripts/cli.py`.

```bash
python3 scripts/cli.py country India
python3 scripts/cli.py country UK --year 2015-2025
python3 scripts/cli.py total --year 2020-2025
python3 scripts/cli.py top --year 2025 --limit 10
python3 scripts/cli.py countries --match germ
python3 scripts/cli.py country Iran --json
```

- `--year`: `latest` (default), `all`, `2019` or `2015-2025`. `top` takes one year.
- `countries` lists the names the source uses. An unclear name returns an error listing similar ones.
- Every command takes `--json`.

## Reading the answer

- **One country can sit under several names.** In 2025 `Iran` has no grants, because they are under `Iran (Islamic Republic of)`. Figure.NZ
  adds up the names of 49 countries. When it does, `country` shows that total first and the published name after it.
  Use one of the two, never their sum. For a "how many people born in Iran" question, use the Figure.NZ total.
- For China the Figure.NZ total includes Hong Kong and Macau, so use the plain `China` row for China alone.
- For other countries, a warning lists recorded names that contain the same word.
- It is **country of birth**, as the person gave it, not previous nationality or ethnicity.
- **Citizenship by descent is not included**, nor are applications, refusals or passports.
- `0` with a note means the source shows `.`, its mark for none.
- Totals come from the published Total row. Don't add up countries.
- A `STALE` warning means a newer year was due: pass it on.

## Source and terms

Department of Internal Affairs data, republished by Figure.NZ under CC BY 4.0. Credit both. Each answer gives the table link,
edition, release date and retrieval time. The first command takes about 8 seconds because figure.nz asks for a pause between requests.

`references/source-notes.md` covers addresses, terms, the cache and error codes. Run `scripts/test_contract.py` for the
offline checks and `scripts/smoke_test.py` for a live one.

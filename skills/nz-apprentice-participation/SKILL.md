---
name: nz-apprentice-participation
description: "Count apprentices in New Zealand each year since 2016 by where they work and what they are training in, from the Ministry of Education. Gives apprentices for the country, a region or a district, and by field of study such as building, electrical, automotive or hospitality, nationally over time or by region for the newest year. Use for how many apprentices work in Canterbury, or how many are training in building. Not for apprenticeship vacancies, pay, how to become an apprentice, completions, single employers, or trainees who are not apprentices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "education"
  thecolab.source_owner: "Ministry of Education"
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
  thecolab.source_url: "https://figure.nz/table/EtCpz2JJEjiPv47V"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Apprentices in New Zealand

Apprentices each year from 2016, by where they work and what they train in, read with `scripts/cli.py`.

```bash
python3 scripts/cli.py area
python3 scripts/cli.py area --region Canterbury --year 2016-2025
python3 scripts/cli.py area --district Hamilton
python3 scripts/cli.py fields
python3 scripts/cli.py fields --region Canterbury
python3 scripts/cli.py fields --field Building --year all
python3 scripts/cli.py fields --level detailed --region Waikato --json
```

- `--year`: `latest` (default), `all`, `2019` or `2016-2025`. Fields by region exist for the newest year only.
- `--level`: `broad` (default, 11 fields), `narrow` or `detailed`. `--field` searches all three, broadest first. A word that is not
  a full field name, such as `plumbing`, returns an error listing the names that contain it.
- Every command takes `--json`.

## Reading the answer

- **The source contradicts itself on Auckland.** For 2025 its regional table says 12,170 and its district table 16,995, for the same
  area. The regional one looks too low, and the same gap runs through every year. The skill warns whenever Auckland is
  involved. Give both figures. Auckland's figures by field come from the lower set.
- `value` is all apprentices. `of_which_new_zealand_apprentices` is part of it, so don't add them.
- **Don't add places or fields.** Someone who worked in two regions counts in both, and once in the total.
- Counts are rounded to the nearest 5, so 0 can mean one or two people.
- The place is where the apprentice works, not where they live.
- These are people training, not people who finished.

## Source and terms

Ministry of Education data, republished by Figure.NZ under CC BY 4.0. Credit both. Each answer gives the table link, edition,
release date and retrieval time. The first command takes about 8 seconds because figure.nz asks for a pause between requests.

`references/source-notes.md` covers addresses, terms, the cache and error codes. Run `scripts/test_contract.py` for the
offline checks and `scripts/smoke_test.py` for a live one.

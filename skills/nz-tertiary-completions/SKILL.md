---
name: nz-tertiary-completions
description: "Count students who completed a tertiary qualification in New Zealand, from the Ministry of Education: by university, polytechnic or wānanga, by level such as bachelors, masters or doctorates, by broad field such as health or IT, and domestic or international, each year since 2016. Use for how many people graduated with a bachelors from Otago last year, or how many IT masters AUT awarded. Not for enrolments, completion or pass rates, graduate jobs or pay, single private providers, named courses, school qualifications such as NCEA, micro-credentials or on-job training."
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
  thecolab.source_url: "https://figure.nz/table/d2qpxVX8krxtbmvn"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tertiary qualification completions in New Zealand

Students who completed a tertiary qualification, by provider, level and field, read with `scripts/cli.py`.

```bash
python3 scripts/cli.py providers
python3 scripts/cli.py providers --provider "University of Otago" --level bachelors
python3 scripts/cli.py providers --provider AUT --level masters --year all
python3 scripts/cli.py providers --provider all --origin both
python3 scripts/cli.py fields --provider "University of Auckland" --field IT
python3 scripts/cli.py fields --sector polytechnics --json
```

- `--provider`: a university, polytechnic or wānanga. Short names such as `AUT`, `Unitec` and `Wintec` work. `Otago` or `Auckland` alone
  fits more than one, so the skill asks which.
- `--sector`: `universities`, `polytechnics`, `wananga`, `public` or `private`. Private providers are not named in the source.
- `--level`: `bachelors`, `masters`, `doctorates`, `honours`, `"Certificates 4"`, `total` or `all`. Left out, one provider shows every level.
- `--year`: `latest` (default), `all`, `2019` or `2016-2025`. Fields and `--origin` exist for the newest year only.
- Every command takes `--json`.

## Reading the answer

- **Don't add rows.** Someone who completed two qualifications counts in each level, field or provider, and once in the total. Use the
  published `Total` rows.
- **The newest year is indicative.** Providers can keep reporting completions through the following year. The skill warns when it applies.
- Counts are rounded to the nearest 5, so 0 can mean one or two people.
- **Unitec and WelTec have confusing row names, but the counts do not overlap.** The source lists "Manukau Institute of Technology and
  Unitec" beside "Manukau Institute of Technology", and "Whitireia & WelTec" beside "Wellington Institute of Technology". The polytechnic
  rows add up to within 220 of their total every year, so neither row includes the other: the first is Unitec's own figure and
  the second Whitireia's, as `also_named` shows. In 2025 WelTec fell from 1,120 to 155 while Whitireia & WelTec rose from
  1,030 to 2,220, so don't read either change as real on its own.
- Honours degrees are in the level 8 row with postgraduate certificates and diplomas, not in `bachelors`.
- The source counts students who completed, not everyone who enrolled, and gives no rate.

## Source and terms

Ministry of Education data, republished by Figure.NZ under CC BY 4.0. Credit both. Each answer gives the table link, edition,
release date and retrieval time. The first command takes about 8 seconds because figure.nz asks for a pause between requests.

`references/source-notes.md` covers addresses, terms, the cache and error codes. Run `scripts/test_contract.py` for the
offline checks and `scripts/smoke_test.py` for a live one.

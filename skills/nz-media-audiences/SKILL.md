---
name: nz-media-audiences
description: "Look up how many New Zealanders watch TV, stream, listen to radio or music, or use YouTube, Netflix and Spotify each day, from NZ On Air's Where Are The Audiences surveys (2014 to now), including children's, Māori and youth media use. Returns the published findings, survey year and report links. No programme ratings, forecasts or PDF tables."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "NZ On Air"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.nzonair.govt.nz/news/?type=research"
  thecolab.allowed_domains: "www.nzonair.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand media audiences

Run from this skill's folder. Python 3 standard library, no key.

```bash
python3 scripts/cli.py findings --json
python3 scripts/cli.py findings --search radio
python3 scripts/cli.py findings 2024 --search Spotify --json
python3 scripts/cli.py findings "children 2025"
python3 scripts/cli.py editions --json
```

- `findings` reads one survey article from NZ On Air's *Where Are The Audiences* series. Without an edition it takes the newest survey of the general population. Give a year or words from a title to pick another. A bare year means that year's general survey where there is one.
- `--search` keeps only passages with those words, matched at the start of words.
- `editions` lists every audience survey since 2014, with its group: `general`, `children` or `other group` (Māori, youth, Chinese and Indian New Zealanders).

Each finding has `text` in NZ On Air's words, its `section`, and `under`, the bullet it was nested in. `meta` holds the edition, year, group, `survey_method` (sample size, ages, margin of error where the article states them) and `documents`, the links to the full reports.

## Reading the answer

- Percentages are mostly daily reach: the share of people surveyed who used something "yesterday". Quote the sentence rather than a bare number, since some figures are changes ("down 8% since 2024") or minutes a day.
- Always give the survey year and group. Children's figures are not general figures. When `group` is not `general`, say so.
- SVOD is paid streaming such as Netflix. BVOD is broadcasters' on demand such as TVNZ+.
- The article is a summary. If a service is not mentioned, the answer is empty with a note. Point to the full report in `documents`, which the skill does not read, or try an older edition. The 2026 article gives no YouTube or Netflix figure. The 2023, 2024 and children's 2025 articles do.
- Do not work out trends across editions. Samples and questions changed.
- Programme ratings from Nielsen, also on the site, are left out because they may not be republished.
- Exit codes: 2 unknown edition, 4 blocked, 5 site down, 6 page changed.

`meta.latest_data` is the article's publication date, not the survey date.

Credit "© NZ On Air" with the source link. Its [terms](https://www.nzonair.govt.nz/copyright-and-terms-use/) allow free, accurate reproduction.

See [source notes](references/source-notes.md) for page details. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (one live answer).

---
name: auckland-planet-fm
description: "Find Auckland, New Zealand community radio shows on Planet FM 104.6 by language, category, weekday or title, including multilingual programmes and published no-show notices. Non-commercial use only. No live status or recordings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Planet FM"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.planetaudio.org.nz/programmes"
  thecolab.allowed_domains: "www.planetaudio.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Planet FM

For non-commercial use. The [station directory](https://www.planetaudio.org.nz/programmes)
credits Planet FM and links to [CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/).
Attribute Planet FM, retain the licence link and do not distribute adaptations.
The [disclaimer](https://www.planetaudio.org.nz/disclaimer) identifies community
and individual creators. Never assume reuse rights to their programmes.

```sh
python3 skills/auckland-planet-fm/scripts/cli.py --json
python3 skills/auckland-planet-fm/scripts/cli.py --language Tamil --day Tuesday --json
python3 skills/auckland-planet-fm/scripts/cli.py --language Maori
python3 skills/auckland-planet-fm/scripts/cli.py --query Khmer --json
python3 skills/auckland-planet-fm/scripts/cli.py --category Health --day Sun --json
```

- Search titles by substring or specify an exact language or culture
  from `available_languages`. Use `--category` with an exact label from
  `available_categories`. Text filters ignore case and macrons. Māori and
  Cook Islands Māori are separate labels. A listing may have multiple
  languages. An empty category list means unknown.
- Filters combine. A full weekday or three-letter abbreviation selects programmes with a slot that
  day. Results keep **all** slots for each matching programme. Without
  a day, include programmes marked “No shows scheduled this week”.
- When `meta.partial` is true, report `skipped_count` and the titles and
  reasons in `skipped`. Lists of languages and categories then cover
  verified cards only. An unverified match on a partial page exits 6.
- Quote times in Auckland local time (NZST/NZDT). Include the station,
  source link, programme link, warning and UTC retrieval time. The week
  and update date are unknown. Never infer calendar dates, a live show
  or a permanent cancellation. No podcasts, audio or downloads.

See [source notes](references/source-notes.md).

---
name: nz-te-matatini
description: "Look up New Zealand national kapa haka festival results in Te Matatini’s archive by year and trophy. Includes published overall placings and ties. Excludes regional competitions, judges’ scores and future schedules."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Te Matatini"
  thecolab.source_type: "official"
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
  thecolab.source_url: "https://www.tematatini.co.nz/the-festival/previous-and-future-festivals/"
  thecolab.allowed_domains: "www.tematatini.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Te Matatini national kapa haka results

Find historical results on the [festival archive](https://www.tematatini.co.nz/the-festival/previous-and-future-festivals/).
Use the year the festival was held. An unlisted year returns the linked
years for reference.

```sh
python3 skills/nz-te-matatini/scripts/cli.py 2025 --json
python3 skills/nz-te-matatini/scripts/cli.py 2023 --category Overall
python3 skills/nz-te-matatini/scripts/cli.py 2007 --category poi --json
```

With no filter, read overall results and all published trophy categories
in those sections. Match the exact category with `--category`, ignoring
case, punctuation separators and macrons. Use `Overall` for the main
placings. Trophy names and award coverage vary by year.

Cite Te Matatini, the festival, year, result URL and UTC retrieval time.
Preserve each heading and all following lines in order. A placing label
can apply to multiple groups. Never infer ranks from line numbers or
split shared placings into separate ranks. The archive excludes some
years. No qualifying lists, committee details or judging data.

© Te Matatini. [Terms and conditions](https://www.tematatini.co.nz/terms-and-conditions/)
require prior written approval to use the brand, logo or Te Matatini o
Ngā Taniwha assets for marketing or promotion. No open licence was found.
See [source notes](references/source-notes.md).

Robots.txt excludes /search/. The CLI reads archive and festival pages directly.

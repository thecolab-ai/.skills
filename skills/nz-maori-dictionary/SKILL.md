---
name: nz-maori-dictionary
description: "Look up Māori and English keywords in New Zealand’s Te Aka Māori Dictionary. Find headwords with macrons, entry links, numbered meanings and pronunciation audio availability. No automatic translation or audio downloads."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "John C Moorfield, Te Aka Māori Dictionary"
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
  thecolab.source_url: "https://maoridictionary.co.nz/"
  thecolab.allowed_domains: "maoridictionary.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Te Aka Māori Dictionary

Look up an English or Māori keyword in [Te Aka](https://maoridictionary.co.nz/). Keep the spelling, macrons and punctuation of the returned headword. Use the ID of the intended entry to see its numbered meanings.

```sh
python3 skills/nz-maori-dictionary/scripts/cli.py search whānau --json
python3 skills/nz-maori-dictionary/scripts/cli.py search water --json
python3 skills/nz-maori-dictionary/scripts/cli.py search "Te Whanganui-a-Tara" --meanings
python3 skills/nz-maori-dictionary/scripts/cli.py word 9019
python3 skills/nz-maori-dictionary/scripts/cli.py word 10062 --json
```

- Both commands accept `--json`. Search returns up to 20 headwords in Te Aka order. A match can be a related phrase or a term whose meaning includes the keyword. Do not treat the first match as a translation.
- Add `--meanings` to search to include the numbered senses already on the page. After a confirmed empty search for “Te …”, the CLI also tries “…, Te”. It uses that page only if it includes the matching headword and reports both URLs.
- Search covers the first page only. Report `returned` with `partial` and give the count and names of any skipped entries. The total is unknown. A load-more control or 20 results sets `paging_complete` to false, otherwise it remains unknown. Narrow the keyword or follow the source link for further results.
- `word` reads one numeric ID. Keep each meaning with its grammatical labels. The link gives examples, related words and references. `pronunciation_listed` refers to an audio control on the page. Playback is unverified.
- Entry dates and update intervals are unknown. Retrieval time is UTC. A failed search does not establish that a word does not exist.

Credit John C Moorfield, Te Aka Māori Dictionary, and link to the entry. The [site](https://maoridictionary.co.nz/) displays a copyright notice. Its [acknowledgements](https://maoridictionary.co.nz/dictionary-info) identify other rights holders. No open licence or commercial reuse grant was identified. See [source notes](references/source-notes.md).

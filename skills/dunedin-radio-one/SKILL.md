---
name: dunedin-radio-one
description: "Check the weekly Radio One 91FM programme in Dunedin, New Zealand by weekday, presenter or show title. Includes presenters, NZ time slots and overnight endings. No live now-playing data, holiday confirmation or audio."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "dunedin"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Radio One 91FM"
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
  thecolab.source_url: "https://www.r1.co.nz/programme"
  thecolab.allowed_domains: "www.r1.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Radio One 91FM in Dunedin

Read the [weekly programme](https://www.r1.co.nz/programme) in New Zealand local time.
Use the published month, weekday, 24-hour times, show title and link in the answer.

```sh
python3 skills/dunedin-radio-one/scripts/cli.py --day sunday --json
python3 skills/dunedin-radio-one/scripts/cli.py --query Breakfast
python3 skills/dunedin-radio-one/scripts/cli.py --day Monday --query Gottage --json
python3 skills/dunedin-radio-one/scripts/cli.py --day Rāhina --presenter "Critic Te Arohi" --json
```

- Omit filters for the full single-page grid. Combine a weekday with title and presenter substrings. Use English names, Mon to Sun or a Māori name from the grid (e.g. Rāapa or Wenerei). Matching ignores case, macrons and quote or dash variants. `total` counts all weekly slots before filtering. The presenter may be unknown.
- Keep warnings for gaps, overlaps and skipped slots. `meta.skipped` and `meta.skipped_names` give the count and names.
- Each show belongs to the day it starts. When `ends_next_day` is true the end falls on the following calendar day, including 00:00. Times use Pacific/Auckland. Unlisted hours are unknown.
- `latest_data` is the month heading. `other_month` flags a mismatch with the NZ retrieval month. The site gives no verified update date. Holiday changes, substitutions and what is currently playing are unknown. `retrieved_at` is UTC.
- Credit Radio One and link to the programme. Its [footer](https://www.r1.co.nz/programme) states copyright Radio One, all rights reserved. No open licence or commercial reuse grant identified. No audio is requested.

See [source notes](references/source-notes.md).

A verified empty listing exits 0. A filter miss exits 2 on a complete populated grid or 6 if slots were skipped.

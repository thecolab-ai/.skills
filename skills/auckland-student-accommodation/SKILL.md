---
name: auckland-student-accommodation
description: "Look up University of Auckland student accommodation weekly rent in New Zealand, contract lengths, room types and library walk times by hall or residence. Published profiles and room tables, no vacancies or offers."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "education"
  thecolab.source_owner: "University of Auckland"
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
  thecolab.source_url: "https://www.auckland.ac.nz/en/on-campus/accommodation/accommodation-options/accommodation-options-comparison.html"
  thecolab.allowed_domains: "www.auckland.ac.nz"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# University of Auckland student accommodation

For private study and research only. Look up one residence in the university’s
[2027 comparison](https://www.auckland.ac.nz/en/on-campus/accommodation/accommodation-options/accommodation-options-comparison.html).

```sh
python3 skills/auckland-student-accommodation/scripts/cli.py 55-symonds --json
python3 skills/auckland-student-accommodation/scripts/cli.py waiparuru-hall --json
python3 skills/auckland-student-accommodation/scripts/cli.py university-hall-apartments --json
```

Use a slug or the full residence name, such as `O’Rorke Hall` or
`Waipārūrū Hall`. Case, macrons, apostrophes and dash styles can vary.
Also accepts `grafton-hall`, `ororke-hall`, `university-hall-towers`,
`carlaw-park-student-village`, `stuart-mccutcheon-house`,
`te-tirohanga-o-te-toangaroa` and `waikohanga-house`. Omit `--json` for text.

Use the residence page for 2027 weekly NZD rates. Report the listed room,
periods, rates and `features` in source order. The profile may also list
`location`, `student_type` and `catering`. Quote the published descriptions. Keep the residence profile's
`meta.agreement_periods` and `agreement_notes` separate from room rates.
An empty `residential_periods` array means the room table gives no period.
Never assign a price to a profile-only term. University
Hall Apartments lists two periods beside just one figure. Do not assign
a separate rate to either period. The 55 Symonds comparison ranges and
residence table disagree as of verification. Flag this when quoting prices.
Keep `meta.note`, `room_notes`, source links and UTC retrieval with the result.
`library_walk` is the comparison page's walking time to the City Campus library.
Show the profile's `profile_library_distance` separately. Estimates can differ.
No vacancies, total costs, eligibility checks or applications.

Report `meta.skipped_count` and `meta.skipped` whenever rows were skipped.

Acknowledge University of Auckland ownership. The [disclaimer](https://www.auckland.ac.nz/en/disclaimer.html)
limits use to private study and research. [Copyright terms](https://www.auckland.ac.nz/en/copyright.html)
require unaltered content, exclude third-party rights and require written
permission for commercial use. See [source notes](references/source-notes.md).

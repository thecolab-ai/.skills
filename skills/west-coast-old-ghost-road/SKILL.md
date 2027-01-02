---
name: west-coast-old-ghost-road
description: "Read The Old Ghost Road on New Zealand’s West Coast by hut or trailhead. Find published section distances, biking and tramping times, and separately dated trail status page labels and advisories. No live conditions, safety decision, route planning or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "west-coast,tasman"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Mōkihinui-Lyell Backcountry Trust"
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
  thecolab.source_url: "https://oldghostroad.org.nz/travel-times-distances/"
  thecolab.allowed_domains: "oldghostroad.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The Old Ghost Road

Use from this folder to read section data from the Mōkihinui-Lyell
Backcountry Trust. Both commands take an optional `--place` substring
matching either endpoint, ignoring case and macrons. Use `--json` for
structured output.

```bash
python3 scripts/cli.py times
python3 scripts/cli.py notices --place 'Ghost Lake' --json
```

- [Travel times and distances](https://oldghostroad.org.nz/travel-times-distances/)
  lists seven sections in published order, including two legs meeting at
  Mōkihinui Forks Hut. Quote distances in km and separate estimated biking
  and tramping durations in hours. These are elapsed times.
- [Trail status](https://oldghostroad.org.nz/trail-status/) groups the route
  into six sections. It combines Goat Creek to Specimen Point and uses
  Northern Trailhead as the final label. Keep these records separate from
  the times. Include the advisory with each quoted status label.
- Always report the source, UTC retrieval time, page modification date
  and warning. Page edits may be months or years old. Individual sections
  have no observation times. Current access, conditions and safety are
  **unknown**, including when the page says OPEN or Nil. The trust warns
  that conditions can change without notice. Do not infer a trip plan.
- Counts apply only to the selected page before and after filtering.
  A missing endpoint on one page may appear on the other.

Copyright Mōkihinui-Lyell Backcountry Trust. Its [terms](https://oldghostroad.org.nz/terms-and-conditions/)
cover bookings and trail use. No open data licence or commercial reuse
permission was identified. Credit and link to the trust.
See [source notes](references/source-notes.md) for parsing and errors.

---
name: au-vision-events
description: "Search Vision Australia events in Australia by date, title, location or category for audio-described performances, tactile tours and library events. Look up listed times, addresses and booking notes, without checking ticket availability or making bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Vision Australia"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.visionaustralia.org/services/staying-connected/events"
  thecolab.allowed_domains: "www.visionaustralia.org"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Vision Australia events

Read the [national listings](https://www.visionaustralia.org/services/staying-connected/events)
from this directory. With no filters the CLI lists all events. Combine
`--date YYYY-MM-DD` and `--search` (case-insensitive substring in the full
title, category or location, ignoring commas and typography). A state or
territory abbreviation on its own, such as `ACT`, matches the location
suffix only. Use `--substring` in place of `--search` for the original
substring matching, including commas and short fragments such as `wa`
in “Waves”. Use a returned `event` identifier for details.

```sh
python3 scripts/cli.py --search online --json
python3 scripts/cli.py --event 2027-05-06/war-worlds-tactile-tour-audio-described
```

- Report the calendar date and overall time window. Assume venue local time,
  including daylight saving where applicable. Online time zone is unknown
  unless printed. A date may pass before the listing disappears. `date_passed`
  is null when Australian local dates might differ. No update time is given.
- With `--event`, include the address, timing lines, labelled costs, audience
  and booking or registration notes where present. Read any warning and
  timing notes together. A tour may precede the show and descriptions can
  contradict the date. Confirm against the linked event. A registration heading
  alone does not establish that registration is open. Other conditions may apply.
  Missing notes don't imply free entry, availability or lack of restrictions.
- Preserve place labels literally. For example, the site prints Sydney, ACT
  for one performance. Verify the venue directly before using that label.
- JSON includes `meta.total` (listed rows), `returned`, `pages`,
  `paging_complete`, `partial` and skipped row details. Overlap between
  pages may hide other events. A miss with skipped events exits 6. Other misses or invalid input exit 2,
  access or network errors 4 or 5 and inconsistent pages 6.

[Terms and conditions](https://www.visionaustralia.org/about-us/governance/core-policies/terms-conditions)
reserve copyright to Vision Australia or its licensors. Except as needed
for viewing or otherwise permitted by the terms or law, reproduction,
adaptation, uploading, framing, public performance, distribution and
transmission require prior written consent. No open or commercial reuse
licence was identified. The MIT licence covers the code.
See [source notes](references/source-notes.md) for parsing limits.

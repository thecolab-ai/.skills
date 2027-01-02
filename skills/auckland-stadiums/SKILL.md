---
name: auckland-stadiums
description: "Find matches, concerts and events on Auckland Stadiums’ What’s On page in New Zealand by title or venue, including Go Media Stadium, Western Springs and North Harbour Stadium. Returns listed dates and event links, not start times or ticket availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Auckland Stadiums"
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
  thecolab.source_url: "https://www.aucklandstadiums.co.nz/whats-on"
  thecolab.allowed_domains: "www.aucklandstadiums.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Stadiums

From this skill folder, list the [What’s On page](https://www.aucklandstadiums.co.nz/whats-on)
or match a phrase in a title or venue, ignoring case and macrons.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py "Western Springs"
python3 scripts/cli.py "Go Media" --json
```

Quote the dates, venue and event link together. Listings may describe whole
seasons or series alongside individual games, including repeat opponents.
A date range does not confirm a session on each day. This page cannot confirm
kickoff times, ticket inventory, cancellations or a complete fixture list.
Follow the event link for updates.

Dates are local to Auckland (Pacific/Auckland). The page has no update date
(`latest_data` is null). Keep the UTC retrieval time and any warnings, including
past listings. `meta.total` counts matches and `listed` counts all event cards
before filtering. See [source notes](references/source-notes.md).

© Auckland Stadiums and Tātaki Auckland Unlimited. The operator’s
[terms](https://aucklandunlimited.com/terms-conditions) prohibit commercial
exploitation. Personal non-commercial or internal business use is permitted.
Reproduce material for information accurately, acknowledge the source and
copyright, and avoid misleading or derogatory contexts. Marks require
permission. See also the [venue policy](https://www.aucklandstadiums.co.nz/terms-and-privacy-policy).
MIT covers the code.

---
name: auckland-museum-events
description: "Check Auckland Museum’s New Zealand weekly listings for exhibitions, tours, school holidays, performances, advertised times and prices. Includes event links. Cannot confirm a specific session, opening on a holiday or ticket availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Auckland Museum Trust Board"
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
  thecolab.source_url: "https://www.aucklandmuseum.com/visit/whats-on"
  thecolab.allowed_domains: "www.aucklandmuseum.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# Auckland Museum weekly events

Read the public What's On page with Python 3.10+ and no key. This site
refuses some cloud servers with HTTP 403. Run it from a home connection.

```bash
python3 skills/auckland-museum-events/scripts/cli.py --json
python3 skills/auckland-museum-events/scripts/cli.py --query maori --json
python3 skills/auckland-museum-events/scripts/cli.py --query tour
```

Search by substring in a title, type or displayed details, ignoring case
and macrons. Give the heading dates and event link. Preserve the museum's
detail lines including admission conditions, locations and recurring times.
Missing prices are unknown. Dollar prices are NZD and times are local to
Pacific/Auckland. The weekly selection may include an off-site venue or
dates outside the heading. Check individual links for exceptions, holiday
closures and availability before treating an event as scheduled.

JSON uses `meta` and `results` from `scripts/provenance.py`. Quote the
returned, shown and total counts and any warning. If `paging_complete`
is false only the initial visible cards were searched. `latest_data` is
the start of the displayed week. Retrieval time is UTC.
See [source notes](references/source-notes.md).

[Website terms](https://www.aucklandmuseum.com/legal/website-terms-of-use)
require copyright holder permission to reproduce material unless expressly
permitted. Return factual listings and links only. The site's
[robots.txt](https://www.aucklandmuseum.com/robots.txt) disallows automated
access to this path for named bots including GPTBot and ChatGPT-User.
Check that your use is allowed.

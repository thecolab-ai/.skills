---
name: au-tv-guide
description: "Look up Australian free-to-air TV programme start and finish times in capital cities by local day, channel number or title. Excludes subscription guides, streams, recordings and live broadcast confirmation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "XMLTV.net"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "12h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://xmltv.net/"
  thecolab.allowed_domains: "xmltv.net,www.xmltv.net"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian free-to-air TV guide

Run from the skill folder. Select Adelaide, Brisbane, Canberra, Darwin,
Hobart, Melbourne, Perth or Sydney. Give a logical channel number, a
title fragment or both. `--title` searches programme titles and subtitles
independently, ignoring case, accents, quote style and dash style.
Add `--date YYYY-MM-DD` for a specific local day. The default is today
in the selected city.

```bash
python3 scripts/cli.py Adelaide --channel 3 --title "SBS World News"
python3 scripts/cli.py Sydney --channel 71 --title "New Zealand" --json
python3 scripts/cli.py Perth --title "Mastermind Australia" --json
```

- Return all matching starts from midnight inclusive to the next midnight
  exclusive in the city’s time zone. A programme already in progress at
  midnight belongs to the previous day. Preserve both timestamps with
  offsets, channel number, channel name and title. Simulcasts can appear
  more than once. Some radio services appear in the feeds.
- Include the listed subtitle, episode code, category and rating when
  relevant. A subtitle can distinguish a match from a break or identify
  an episode. Only call a listing previously shown if the guide flags it.
  An absent flag leaves repeat status unknown.
- Report the matching count, any selected channels with gaps and the
  original UTC retrieval time. Mention skipped records or unreadable
  subtitles by count and name. The last scheduled stop in the usable city listings
  is `latest_data` when programmes are listed. Coverage may be shorter
  than a week. Zero means no matching starts were listed. A channel
  with no listings appears in the gaps and its schedule remains unknown.
  If the whole file lists only channels, report that no schedule was
  supplied. A gap on a selected channel with programmes can make a
  search inconclusive. The guide cannot confirm a live broadcast.
- [XMLTV.net](https://xmltv.net/) supplies free community guides for
  personal TV systems. Its [usage notes](https://www.xmltv.net/about-and-using-xml-files/)
  recommend checking every 12 hours. No explicit redistribution or
  commercial licence was found. Credit the provider and link the guide.
  Only schedule facts are cached locally for up to 12 hours.

See [source notes](references/source-notes.md).

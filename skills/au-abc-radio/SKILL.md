---
name: au-abc-radio
description: "Read ABC Local Radio schedules in Australia by capital city and guide date. Includes station-local programme start and end times, listed presenters and programme links. No audio, national networks, regional stations or live airing confirmation."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Australian Broadcasting Corporation"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.abc.net.au/sydney/station-epg"
  thecolab.allowed_domains: "www.abc.net.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ABC Local Radio guide

Run from the skill folder with Python 3.10+, IANA time zone data and network access.

```sh
python3 scripts/cli.py Sydney
python3 scripts/cli.py Darwin --json
python3 scripts/cli.py Perth --json
```

- Choose Sydney, Melbourne, Canberra, Brisbane, Adelaide, Perth, Hobart or
  Darwin. City names ignore case, accents, quotes and surrounding spaces.
  Add `--date YYYY-MM-DD` for another guide day. Omit it for
  today's date in the selected city. The available date range varies.
- Use the local start and end timestamps with their offsets. Each request
  reads one ABC guide day. Check the actual coverage bounds. It can start
  after midnight and end the next morning. A broadcast in the early hours
  can appear on the previous guide day. Keep repeated slots around news
  breaks. No confirmation of what's airing live.
- Give the guide date, station, guide URL, ABC credit, UTC retrieval time
  and counts. Presenter and link fields can be unknown. Report any gaps,
  skipped items or partial coverage. No update timestamp is supplied.
- Invalid input exits 2, missing time zone data 3, blocked requests 4,
  network errors 5 and unavailable or unverifiable guides 6.

[ABC Terms of Use](https://help.abc.net.au/hc/en-us/articles/360001548096-ABC-Terms-of-Use)
reserve rights to the ABC and its licensors. Personal, non-commercial use
only. Other reproduction or reuse requires prior written permission unless
specifically allowed. MIT covers code. See [source notes](references/source-notes.md).

[www.abc.net.au robots.txt](https://www.abc.net.au/robots.txt)
disallows all paths for named agents including ChatGPT-User, ClaudeBot,
GPTBot and Meta-ExternalAgent. Crawl delays are five seconds for Googlebot,
Googlebot-Image, Bingbot and Slurp, and two seconds for FlipboardProxy.
Check the rules for your agent before use.

An empty `formattedScheduleArray` for the requested station, zone and date exits 0 with `results: []`.
The four named time blocks also count as empty when all four explicitly list zero items. Incomplete empty guides exit 6.

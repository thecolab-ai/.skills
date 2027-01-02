---
name: melbourne-market-events
description: "List upcoming Queen Victoria Market events in Melbourne, Australia, including night markets, family activities and tours. Gives printed dates, schedules, price labels, category tags and links. Excludes ongoing activities, stall locations and bookings."
license: MIT
compatibility: "Requires Python 3.10+, time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Queen Victoria Market"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://qvm.com.au/whats-on/"
  thecolab.allowed_domains: "qvm.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queen Victoria Market events

Read the dated Upcoming Events section of the [market calendar](https://qvm.com.au/whats-on/).
Run from this skill directory.

```sh
python3 scripts/cli.py
python3 scripts/cli.py --json
```

- Report the title, printed date label, listing range, schedule and
  price label together. Use local Melbourne time (AEST or AEDT).
  Dollar labels are assumed AUD. Include any `time_warning` verbatim.
- Use `categories` for questions about the market’s tags such as Kids &
  Family, Weekend or Music. Null means unverified. A tag alone does
  not establish admission conditions or a session date.
- A recurring event can show one date inside a longer range. Do not
  infer daily sessions, an end time on another day, admission conditions,
  availability or “on now” status. Link to the event for details.
  The listing gives the market as venue. Exact locations within it,
  featured promotions and the separate always-on section are outside scope.
- Include the source URL, UTC retrieval time, returned count and total.
  The page has no known revision date. Report partial coverage and skipped
  card positions with their titles where available. No booking or ticket checks.

© Queen Victoria Market. The [site footer](https://qvm.com.au/whats-on/)
reserves all rights. No open licence or commercial reuse grant identified.
Check permission before republication. See [source notes](references/source-notes.md).

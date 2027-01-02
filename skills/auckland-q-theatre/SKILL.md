---
name: auckland-q-theatre
description: "Search Q Theatre’s Auckland programme in New Zealand by title or category. Look up festival lineups or one show’s published performance times, duration and advertised ticket price wording. Excludes seat availability, final fees and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Q Theatre"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.qtheatre.co.nz/shows"
  thecolab.allowed_domains: "www.qtheatre.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Q Theatre programme

Read the [main programme](https://www.qtheatre.co.nz/shows) from this directory.

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py --category Music
python3 scripts/cli.py --title "Festival" --json
python3 scripts/cli.py --show lotr-in-90 --json
```

Search by title fragment or exact category ignoring case. To see the dates,
price and duration panel for one show, copy its `slug` to `--show`. A missing
match is an error. Examples depend on the current programme.

- The main listing excludes featured banners and promotions. Quote the date
  label and link. A run, season or festival can span many days without daily
  performances. The individual times on a season page can refer to an opening
  only. Missing price, duration or times are unknown.
- Festival and season pages may have `child_shows` even when individual times
  are unavailable. Use each show's slug for its own details. A link does
  not establish admission under a shared ticket.
- Show times are Pacific/Auckland. Exclude dates flagged as passed from future
  events. Today's performances may have ended. Keep advertised NZD price
  ranges and extra fees together. BF denotes a booking fee. Confirm prices,
  cancellations, accessibility and availability with Q Theatre.
- Cite Q Theatre, event URL, advertised dates and UTC retrieval time. No
  publication date supplied. `latest_data` is the latest verified end date
  in the programme. `total` counts all cards on the single listing page,
  `returned` counts matches. Report `partial` and name `skipped` listings or
  details. See [source notes](references/source-notes.md).

[Q Theatre terms](https://www.qtheatre.co.nz/terms-and-conditions) reserve
copyright in the text and images. Reproduction requires written permission
except as permitted under the Copyright Act 1994. No open licence identified.
Credit Q Theatre and link to the show. MIT covers the code.

A complete empty programme exits 0. A filter miss exits 2 on a readable list or 6 if skipped cards could hide the match.

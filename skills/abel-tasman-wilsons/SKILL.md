---
name: abel-tasman-wilsons
description: "Look up Wilsons Abel Tasman water taxi times, one-way fares and beach pick-up restrictions in New Zealand by season and stop, from Kaiteretere (Kaiteriteri) to Tōtaranui. No live availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "tasman"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Wilsons Abel Tasman"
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
  thecolab.source_url: "https://www.abeltasman.co.nz/sailing-timetables/"
  thecolab.allowed_domains: "www.abeltasman.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Wilsons Abel Tasman water taxi

Use the operator's [seasonal tables](https://www.abeltasman.co.nz/sailing-timetables/) for published stops and direct one-way NZD fares. Choose the stated season and check its date range. No trip planning, live departures, availability or booking.

```sh
python3 scripts/cli.py high --json
python3 scripts/cli.py shoulder --stop Awaroa
python3 scripts/cli.py low --stop Tonga --json
```

- High covers November to March, shoulder covers April and October, and low covers May to September at verification. These recurring periods have no published year or update date. Use the returned period (`meta.latest_data`). Retrieval time is UTC.
- Optional `--stop` matches a substring ignoring case, accents, quote style and dash style. Kaiteriteri also matches the operator’s Kaiteretere. Unknown stops or seasons are errors.
- Each result is one stop in one direction. Count fields refer to these rows across both tables on one page. Service headings identify columns. Use the actual stop cell in Pacific/Auckland time, including “No stop”, drop-off restrictions and symbols. A dash gives a null fare, never a free trip.
- If `meta.partial` is true, report `skipped_count` and the affected directions, stops and reasons in `skipped`. The total includes skipped rows. An omitted row says nothing about whether a boat stops there.
- **Include the seasonal notes with results.** They specify Christmas cancellations, booking and pickup restrictions, marker meanings, vessel changes and fare conditions. Markers change between seasons. Via Tōtaranui may cost extra. Different fares at Tonga Quarry and conflicting return times in low season remain as published.
- Network refusals, rate limits and unexpected layouts return nonzero exits with error details. JSON has `meta` and `results` with `error` on failure.

© Wilsons Abel Tasman National Park Limited. All rights reserved. [Terms and conditions](https://www.abeltasman.co.nz/terms-conditions/). No open licence found for reuse.

See [source notes](references/source-notes.md) for parsing details.

Robots.txt permits search and reference use, excludes AI training and blocks named crawlers including GPTBot, ClaudeBot and CCBot.

---
name: nelson-theatre-royal
description: "Check the Theatre Royal Nelson programme in New Zealand for upcoming shows and box office notices, then look up listed times, ticket prices, extra fees and duration by show. No seat availability or booking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "nelson"
  thecolab.place: "nelson"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Theatre Royal Nelson"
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
  thecolab.source_url: "https://www.theatreroyalnelson.co.nz/"
  thecolab.allowed_domains: "www.theatreroyalnelson.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Theatre Royal Nelson programme

Read the venue's [programme](https://www.theatreroyalnelson.co.nz/) from this directory. Leave at least three seconds between commands to respect the site's crawl delay.

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py --find Tawauwau --json
python3 scripts/cli.py --show kabuliwala --json
```

- The first command lists the homepage cards with date spans, labels, links, box office hours and homepage notices. It includes the venue address and box office phone when verified together in the footer. Keep closure messages with the hours. They can omit the year. Check `past_date` in Pacific/Auckland time.
- Use `--find` for part of a title, ignoring case, accents, quotes and dash styles. It filters the programme locally. If `partial`, report `skipped_count` and `skipped` for unverified cards, times or tickets. A miss on an incomplete programme exits 6.
- Use the exact `show` slug from the current list for details. The example changes with the programme. This checks the event's identity, scheduled status and date span, then reads local show time labels, duration if present, price tiers, ticket conditions and any fee note. A date span does not imply a performance every day. Report warnings for unlisted times or prices. If only a venue notice and hours remain, the programme is unknown.
- Preserve dollar amounts as printed. No currency code or final checkout amount is inferred. Null is unspecified. A label or price does not confirm availability. No booking site access.
- JSON `meta` gives the programme and source URLs, latest listed show date (`latest_data`), UTC retrieval time, total and returned show counts and single-page completeness. Update date unknown. Unknown slugs exit 2, network refusals 4, network failures 5 and changed or inconsistent data 6.

© Theatre Royal Nelson. No open licence identified. [Privacy policy](https://www.theatreroyalnelson.co.nz/privacy-policy/). Check permission for reuse. See [source notes](references/source-notes.md).

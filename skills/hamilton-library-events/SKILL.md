---
name: hamilton-library-events
description: "Look up Hamilton City Libraries events in New Zealand this week, next week, this month or next month. Filter published activities by audience, branch or title. Excludes booking availability and session times."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.place: "hamilton"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Hamilton City Libraries"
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
  thecolab.source_url: "https://hamiltonlibraries.co.nz/all-events/whats-on"
  thecolab.allowed_domains: "hamiltonlibraries.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hamilton Library Events

List activities in the Hamilton City Libraries [calendar](https://hamiltonlibraries.co.nz/all-events/whats-on).
Give the calendar period, NZ retrieval date and event links with the answer.

```sh
python3 skills/hamilton-library-events/scripts/cli.py this-week --json
python3 skills/hamilton-library-events/scripts/cli.py this-week --query children
python3 skills/hamilton-library-events/scripts/cli.py next-month --query book --json
```

- Choose `this-week`, `next-week`, `this-month` or `next-month` as defined by the NZ site. Cards can span months, include past dates or omit a year. No update date is published. Freshness is unknown. `retrieved_at` is UTC.
- `--query` searches the title, displayed location, tags, badges and optional `description`. It ignores case, accents, quote styles and dash styles, and matches Māori/Maaori and whānau/whaanau. Check the matched wording. A mention of a branch, date or price in a description does not confirm a session there. Some “Multiple locations” cards omit branch names.
- `total` counts all listings before filtering, including recurring activities once. All pages are required.
- Report `labels` as written. Check each event link for session dates, local times, closures, accessibility, fees and booking requirements. A card alone cannot confirm a session.
- The [site footer](https://hamiltonlibraries.co.nz/all-events/whats-on) credits copyright to Hamilton City Libraries. No open licence or commercial reuse grant identified. Attribute the library and link to listings.

See [source notes](references/source-notes.md).

Warnings identify unknown locations, unreadable descriptions and skipped cards. Source offsets and totals include skipped cards. A verified empty calendar exits 0 with a warning. A search with no match on a partial list exits 6 because the missing information could change the answer.

---
name: nz-symphony-orchestra
description: "Look up New Zealand Symphony Orchestra (NZSO) performance dates and local times by city, programme, composer or month. Personal non-commercial use only. Covers the What’s On list, excluding ticket availability and exact venues."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "New Zealand Symphony Orchestra"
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
  thecolab.source_url: "https://www.nzso.co.nz/events"
  thecolab.allowed_domains: "www.nzso.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZSO performance times

For personal, non-commercial use only. Check [NZSO terms](https://www.nzso.co.nz/terms-and-conditions) before use. NZSO permits copies reasonable for viewing and one permanent personal reference copy. Other use or redistribution requires prior written approval. Avoid interfering with the site or creating excessive load.

```sh
python3 skills/nz-symphony-orchestra/scripts/cli.py --city Wellington --json
python3 skills/nz-symphony-orchestra/scripts/cli.py --query Beethoven
python3 skills/nz-symphony-orchestra/scripts/cli.py --city "New Plymouth" --month 2027-03 --json
```

- Supply one or more filters. City matches either complete displayed name or the full bilingual label. Query matches part of the title, event type or NZSO composer label. Both filters ignore case, macrons, apostrophes and dash style. Month uses YYYY-MM in NZ.
- `composers` preserves NZSO’s filter text where supplied. It can include artists or groups. A missing label leaves the repertoire unknown.
- If `composer_unreadable` is set, keep the performance time and report the warning. A damaged label can leave composer matches incomplete.
- Report `skipped_count` and `skipped` when present. The total includes unreadable cards.
- Give the title, listed location, NZ time with UTC offset, any `time_note` and the programme link. The displayed clock takes priority if a sort time disagrees. Always flag that discrepancy.
- `total` counts performances across the [list view](https://www.nzso.co.nz/events), including repeats and potentially past dates. One fetch includes the cards paginated in the browser. The list excludes events without a performance card. No season completeness guarantee.
- `latest_data` is the page publication timestamp. Retrieval is UTC. Listing labels may be stale. Check each link for the venue, schedule changes and tickets.

See [source notes](references/source-notes.md).

---
name: melbourne-acmi
description: "Look up Melbourne, Australia ACMI films, exhibitions, workshops, talks and festivals by title, event type or Free badge. Returns advertised schedule wording and links, excluding session availability and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "ACMI"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.acmi.net.au/whats-on/"
  thecolab.allowed_domains: "www.acmi.net.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACMI Melbourne programme

Run from the skill folder. Filter by a title fragment or exact event
type, ignoring case. Combine with `--free` to require the Free badge.

```bash
python3 scripts/cli.py --kind Film --free
python3 scripts/cli.py --title "Relaxed Visits" --json
```

With no filters, return all cards on the main [What's on page](https://www.acmi.net.au/whats-on/).
Include the matching and listed counts, programme links, titles, tags and
schedule lines in order. Include printed button wording from `action_labels`
where present. “Register Interest” does not confirm a place. Report
`skipped_count` and `skipped` for unreadable cards. A miss on a partial
listing exits 6. Preserve times, recurring dates, online labels
and qualifications. Times are local to Melbourne (AEST or AEDT).
The page update is `latest_data`. Record the UTC retrieval time too.

This is a featured programme. A season may contain multiple films and a
date range may have gaps. Individual sessions, capacity, cancellations,
registration requirements and tickets are outside coverage. A missing
Free tag leaves pricing unknown. No match leaves availability unknown.

Credit ACMI when sharing the filtered text. Under [ACMI's website terms](https://www.acmi.net.au/about/terms-conditions/websites-terms-of-use/)
text is CC BY unless otherwise indicated. Images, audio, video and
third-party content have separate rights. See [source notes](references/source-notes.md).

The www.acmi.net.au robots.txt requires 10 seconds between requests and excludes /api/ on that host.

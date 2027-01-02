---
name: christchurch-court-theatre
description: "Look up NZSL interpreted, relaxed and audio described performances at The Court Theatre in Christchurch, New Zealand. Check start and touch tour times for one production. No bookings or live seat counts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "The Court Theatre"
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
  thecolab.source_url: "https://courttheatre.org.nz/whats-on/access/"
  thecolab.allowed_domains: "courttheatre.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The Court Theatre accessible performances

Search the [access calendar](https://courttheatre.org.nz/whats-on/access/)
for Christchurch. The list excludes ordinary performances.

```sh
python3 skills/christchurch-court-theatre/scripts/cli.py --json
python3 skills/christchurch-court-theatre/scripts/cli.py --access nzsl
python3 skills/christchurch-court-theatre/scripts/cli.py --show the-mousetrap --json
```

- Filter by `nzsl`, `audio`, `relaxed` or `communication`. A category
  can have no matching dates. Use an exact slug or a unique title fragment
  with `--show` for start and touch tour times. Matching ignores case, accents,
  quotes and dash styles. Ambiguous titles return candidate slugs.
  Shows leave the calendar over time.
- Give the title, access type, Christchurch local date, available times
  (NZST/NZDT), source links and UTC retrieval time. Null means unknown.
  Without `--show` only dates are checked. Keep the pre-show touch tour
  separate from the performance. Confirm changes with the theatre.
- The calendar has no stated update time. No seat or ticket checks.
- If `meta.partial` is true, report `skipped_count` and `skipped`. Unverified
  listings or times count towards the total. If none can be verified for
  the request on an incomplete calendar, the command exits 6.

Copyright The Court Theatre. Its [terms](https://courttheatre.org.nz/terms-conditions/)
cover ticket sales and warn that site details can change. No open licence
was identified. The [robots policy](https://courttheatre.org.nz/robots.txt)
signals search=yes, ai-train=no, use=reference and disallows some crawlers.
Use only as a factual reference with links and check permission before reuse.
See [source notes](references/source-notes.md).

---
name: qld-ergon-outages
description: "Check Ergon Energy Network power outages in regional Queensland, Australia by suburb, council, postcode or event ID. Read published streets, affected customers, start time, crew status and estimated fix when given. Excludes Energex and individual property checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "utilities"
  thecolab.source_owner: "Ergon Energy Network"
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
  thecolab.source_url: "https://www.ergon.com.au/network/outages/outage-finder/outage-finder-text-view"
  thecolab.allowed_domains: "www.ergon.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ergon Energy Network outages

Check reported electricity interruptions across regional Queensland using
the [Ergon Outage Finder text view](https://www.ergon.com.au/network/outages/outage-finder/outage-finder-text-view).
South East Queensland's Energex network is separate.

```bash
python3 skills/qld-ergon-outages/scripts/cli.py --limit 3
python3 skills/qld-ergon-outages/scripts/cli.py --json
```

Optionally give a suburb or council fragment, exact four-digit postcode
or exact event ID as the first argument. Matching ignores case. Omit the
query to see the register in page order. The default limit is 20 (1–1000).
Check `meta.listed_events`, `matched`, `returned` and `truncated`.

Use each event's type and start time. The text view can include scheduled
outages. A listing is no confirmation that service is currently interrupted.
Keep the event ID, source URL, update and retrieval times, status and
`timing_label` with its exact `timing_value`. Ergon uses local AEST (UTC+10
year-round), with dates in day/month/year order. Estimates can change.
“Under Investigation” supplies no restoration time.

Each entry in `locations` pairs a suburb with its listed streets. Null means
unknown. Postcodes and affected customer counts apply to the **whole event**.
Never assign all of them to one suburb. Coverage is unknown, even when
the page is recent. Missing results do not establish supply or safety.

The site sometimes refuses cloud servers or serves old snapshots. Try a
home connection if blocked. The [terms of use](https://www.ergon.com.au/network/contact-us/terms-of-use)
restrict use of EQL Group intellectual property without written agreement.
No open licence was identified. Link to Ergon and check permission before
reuse or redistribution. Do not access login portals. See
[source notes](references/source-notes.md) for parsing and freshness checks.

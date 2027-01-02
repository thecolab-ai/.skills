---
name: gosford-stadium
description: "Check event dates, Mariners matches and listings at polytec Stadium in Gosford on the NSW Central Coast, Australia. Read explicitly labelled gate and kickoff times from a selected event. No ticket sales, seats or inferred start times."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "gosford"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "polytec Stadium (VenuesLive)"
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
  thecolab.source_url: "https://polytecstadium.com.au/whats-on/"
  thecolab.allowed_domains: "polytecstadium.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gosford stadium events

Read the [polytec Stadium calendar](https://polytecstadium.com.au/whats-on/) in Gosford, NSW.

```bash
python3 skills/gosford-stadium/scripts/cli.py --match Wellington
python3 skills/gosford-stadium/scripts/cli.py --json
```

- Omit filters for the calendar or use a title fragment. `--match "Mariners vs Wellington"` also matches CCM v Wellington. Closure notices are counted separately and excluded. Results cover the cards on this page. They can include multiple matches under one event.
- For gate or kickoff details run the CLI with `--detail` and an exact `event_id` from the listing. IDs come from URLs and can mention different teams. Always use the title and listed date. Detail mode waits ten seconds between requests. Leave ten seconds between commands on this host.
- Report the calendar date in Australia/Sydney time, the event URL and any explicit `timing_lines`. Include `timing_notes` for published cinema start wording or a pending-details notice. A null value means no recognised standalone gate or kickoff lines. Other times may appear in prose. Card times are withheld because they can differ from actual kickoffs or show midnight. Never infer a start from a card, ID, title or gate time.
- Report `meta.skipped_count` and `meta.skipped` for partial calendars. Give matched and total counts, source link, UTC retrieval time and page modification timestamps where known. Calendar page modification can predate event changes. Live availability, cancellation status and tickets are unknown. See [source notes](references/source-notes.md).
- Unknown searches and IDs on populated calendars exit 2, missing zone data 3, access or network errors 4 or 5, unverifiable pages 6.

© polytec Stadium, a Central Coast Council venue operated by VenuesLive. The [disclaimer](https://polytecstadium.com.au/disclaimer/) says details may change without notice and calls for confirmation with the stadium. No open licence or commercial reuse grant identified. Attribute the source and check reuse permissions.

Allow at least ten seconds between stadium requests per robots.txt.

Blank calendars and pages containing only closure notices exit 6. Future dates remain unknown.

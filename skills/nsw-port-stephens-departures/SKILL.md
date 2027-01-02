---
name: nsw-port-stephens-departures
description: "Look up NSW, Australia Port Stephens scheduled departures today and tomorrow on the Love Port Stephens board. Find Tea Gardens Ferry and Nelson Bay tour or cruise times by service, vessel or operator, with listed durations. Excludes availability, fares, boarding locations and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "port-stephens"
  thecolab.category: "transport"
  thecolab.source_owner: "Love Port Stephens"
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
  thecolab.source_url: "https://loveps.com.au/departures/"
  thecolab.allowed_domains: "loveps.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Port Stephens departures

Read the [Love Port Stephens board](https://loveps.com.au/departures/) for listed Tea Gardens Ferry sailings and local tours in NSW, Australia.

```bash
python3 skills/nsw-port-stephens-departures/scripts/cli.py --match "Tea Gardens Ferry"
python3 skills/nsw-port-stephens-departures/scripts/cli.py --match "Dolphin Discovery" --json
python3 skills/nsw-port-stephens-departures/scripts/cli.py --json
```

- Default to the entire board. Optionally select `--day today` or `--day tomorrow` in Australia/Sydney, or match part of an operator, vessel or service name ignoring case, accents, quotes and dashes. Include local dates and UTC offsets. Keep each direction's exact service name.
- Report scheduled times, operator, vessel and duration where supplied, the board's UTC update, retrieval time, source URL and matched/total counts. Flag `already_due` times as reached at retrieval. JSON `paging_complete` applies only to the published board. It can omit earlier departures and entire services. Counts cover verified rows. Include skipped event names and counts on partial boards.
- For ferry entries always give the [operating days FAQ](https://loveps.com.au/tea-gardens-ferry/) alongside the times, with the separate retrieval time and unknown FAQ date. Highlight any conflict and say the sailing is unconfirmed. At verification the board showed trips on Christmas Day despite an explicit FAQ exception.
- Include a “sold out” board label when present. An unmarked departure gives no assurance of available seats.
- The board timestamp records the page update. Operator confirmation, cancellations, boarding locations, seats and fares are unknown. The source supplies a generic Nelson Bay location even for departures labelled Tea Gardens. Never infer boarding details from it.
- A dated board with matching zero counts returns no listed departures. Exit 2 means invalid input or no match on a populated board, 3 missing time zone, 4 blocked access, 5 network failure or a standalone temporary-outage notice, 6 an unreadable, incomplete or inconsistent board, including a notice mixed with listings. Report missing or stale update warnings. Absence cannot establish that service has stopped.

The [publisher's FAQs](https://loveps.com.au/faq/) describe operator-specific terms. No open licence or commercial reuse grant found for the departure board. Attribute Love Port Stephens, link to the board and check permission before republication. See [source notes](references/source-notes.md).

The robots.txt exclusion for /api/storage/ does not cover the board or FAQ.

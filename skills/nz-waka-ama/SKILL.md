---
name: nz-waka-ama
description: "Look up Waka Ama Aotearoa New Zealand races, regattas and have-a-go events by month, venue or title, including hosts, listed distances, sanctioning wording, date ranges and online entry deadlines. No entries, live status or results."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Waka Ama Aotearoa NZ Inc"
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
  thecolab.source_url: "https://wakaama.co.nz/racecalendar"
  thecolab.allowed_domains: "wakaama.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Waka ama events in New Zealand

Read the [Waka Ama Aotearoa NZ race calendar](https://wakaama.co.nz/racecalendar).
Run from the repository root.

```bash
python3 skills/nz-waka-ama/scripts/cli.py --month 2027-02 --search Omokoroa
python3 skills/nz-waka-ama/scripts/cli.py --search "Sprint Nationals" --json
python3 skills/nz-waka-ama/scripts/cli.py --event 2413
python3 skills/nz-waka-ama/scripts/cli.py --event 2524 --json
```

Omit filters for the entire published race calendar. The month is the
start month. Search titles, venues and distance or event type by substring,
ignoring case and macrons. Karāpiro also matches Karaapiro. Keep title
qualifiers such as “Subject to Sanctioning”, TBC venues and any additional
labels.

Use an event ID from the listing alone for the host, full date label and any
deadlines in the Online Entries section. Entry and roster deadlines differ.
Quote the dates and times as printed. The deadline time zone is unstated.
Start dates are compared with today in Pacific/Auckland. A start date
may have passed while a multi-day event continues.

Coverage is partial. No entry forms, rosters, attachments, outside event
sites or results. Updates, entry availability and cancellations are
unconfirmed. Missing information is unknown. Include warnings and link
back to the event.

JSON includes the source URL, UTC retrieval time and listed and returned
counts. The calendar has no update date, paging or independent total.
Invalid or unmatched filters on populated months exit 2. Access and network
failures (including external redirects) exit 4 or 5. Missing or inconsistent
pages exit 6.

© Waka Ama Aotearoa NZ Inc. All content is marked copyright.
[Policies and documents](https://www.wakaama.co.nz/pages/view/1005972)
give no open licence or commercial reuse grant for this calendar.
Check permission before reuse. See [source notes](references/source-notes.md).

Report any `skipped_count` and named `skipped` cards with the verified
events. A calendar with no verifiable events, a requested month without
verified rows, or a miss with skipped cards exits 6. Coverage of unlisted
months is unknown.

---
name: melbourne-mcg
description: "Look up Melbourne Cricket Ground (MCG), Australia match dates, starts and gate times, including accessible gates. Covers dated event cards on the stadium events page. Excludes interactive calendar results, tickets and live scores."
license: MIT
compatibility: "Requires Python 3.10+ with Australia/Melbourne timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Melbourne Cricket Ground"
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
  thecolab.source_url: "https://www.mcg.org.au/events"
  thecolab.allowed_domains: "www.mcg.org.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne Cricket Ground

Search the [MCG events page](https://www.mcg.org.au/events) by local date, text or both. `--title` searches substrings in the title, category and card notes, plus whole words in sequence in the URL slug. Omit filters to list all dated cards. For details pass the exact slug (last part of the current event URL). Examples leave the calendar over time.

```sh
python3 scripts/cli.py --title England
python3 scripts/cli.py --title "Bledisloe Cup"
python3 scripts/cli.py --date 2027-07-31
python3 scripts/cli.py --event 2027-afl-round-13-carlton-v-essendon
python3 scripts/cli.py --event 2027-bledisloe-cup-wallabies-v-all-blacks --json
```

- Report the event, any day or round notes, start time, date, URL and retrieval time. Interpret times as Australia/Melbourne including daylight saving. The year comes from the event path and is checked against the weekday. `latest_data` is the latest matched event date. No page update time is known.
- Gate table rows appear only with `--event`. Keep labels, gate descriptions and printed times together. Include relevant `gate_notes` from the stadium alongside the table, especially closures. Closed gates can have no time. A null table means neither Gates nor Gate Opening Times was found. TBC or null times are unknown. No seat, ticket, cancellation or entry checks.
- When `meta.partial` is true, report `skipped_count` and identify the affected cards or gate rows from `skipped`. A search with no verifiable match on a partial page exits 6.
- Counts distinguish all dated cards and unique events after combining repeated promotions. Scope is the single HTML page. The separate interactive calendar and undated experiences are excluded. Past dates are flagged and gate detail withheld.
- Exit 2 covers no match on a populated page, invalid filters or past detail. Exit 4 means blocked or rate limited, 5 fetch failure and 6 changed or conflicting data.

© Melbourne Cricket Ground. The [policies page](https://www.mcg.org.au/about/governance/policies) links to [competition and promotion terms](https://www.mcg.org.au/about/governance/policies/terms-and-conditions). No open licence or commercial reuse grant identified. Attribute the MCG and check permission before reuse. See [source notes](references/source-notes.md).

Undated attractions alone cannot confirm an empty calendar. A page without dated cards exits 6.

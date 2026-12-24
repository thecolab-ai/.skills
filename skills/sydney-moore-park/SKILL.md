---
name: sydney-moore-park
description: "Look up games at the Sydney Cricket Ground (SCG) and Allianz Stadium, Moore Park, Australia. Find team fixtures, date ranges, public and member gate times and separate kickoffs for a double header. Excludes tickets and live scores."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "sport"
  thecolab.source_owner: "Venues NSW"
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
  thecolab.source_url: "https://www.sydneycricketground.com.au/events"
  thecolab.allowed_domains: "www.sydneycricketground.com.au,www.allianzstadium.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Moore Park events and gate times

From the skill folder, select the Sydney Cricket Ground (scg) or Allianz
Stadium (allianz). Omit --name for the entire calendar, or supply part
of a title, such as a team name, ignoring case. With one matching event,
add --details for its labelled timing panel.

~~~bash
python3 scripts/cli.py scg --name "Pink Test"
python3 scripts/cli.py allianz --name "Brisbane Roar" --details --json
~~~

- Give the title, category, dates and calendar time with the event link.
  Use Australia/Sydney time (AEST or AEDT). All times are provisional.
  A date range may be a window awaiting a fixture date. Never assume
  the event runs every day, or that noon is a confirmed start.
- Distinguish calendar time from the separate event panel. Quote each
  label and time together, including member gates, public gates and
  distinct kickoffs. Null timings mean unknown. A page mentioning TBC
  or possible changes can refer to access or other arrangements.
  Absence of such wording does not confirm the event.
- Include the venue calendar URL and UTC retrieval time, plus the event
  retrieval time for details. Last update and cancellation status are
  unknown. No tickets, other venues, results, access rules or prose
  schedules. Each calendar is a single page. State the matched and total
  counts, noting skipped cards and reasons for partial data.
- Invalid input, no match or ambiguous detail selection exits 2. Missing
  time zone data exits 3, access refusal 4, network failure 5, stale,
  changed or inconclusive results 6.

© [Sydney Cricket Ground](https://www.sydneycricketground.com.au/events)
and [Allianz Stadium](https://www.allianzstadium.com.au/events) | Venues
NSW, per the calendar footers. No open licence or commercial reuse
permission identified. Check permission for reuse. Robots allow these
paths at the [SCG](https://www.sydneycricketground.com.au/robots.txt)
and [Allianz](https://www.allianzstadium.com.au/robots.txt).
See [source notes](references/source-notes.md).

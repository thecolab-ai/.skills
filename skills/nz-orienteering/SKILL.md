---
name: nz-orienteering
description: "Find upcoming New Zealand orienteering, rogaine, sprint and mountain bike events in the Orienteering NZ calendar by club, type, place, title or day. No start times, entries or results."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Orienteering New Zealand"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.orienteering.org.nz/events/"
  thecolab.allowed_domains: "www.orienteering.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Orienteering New Zealand

Run from the skill folder. No filters returns all listings that end today
or later. For example, check Otago mountain bike events, the second day of
the Taranaki championships or a meeting at Riverhead Forest.

```bash
python3 scripts/cli.py --type MTB --club Otago
python3 scripts/cli.py --on 2027-01-24 --search Taranaki --json
python3 scripts/cli.py --search Riverhead --json
```

Combine filters as needed. Club and type match whole published labels, such
as `North West` or `Rogaine`. `MTBO` and `mountain bike` also match the
`MTB` tag. Search matches part of a name or location.
Matching ignores case, macrons, quotes and dash styles. Dates include both
ends. Use calendar days as printed, with today in Pacific/Auckland. No times are inferred.

Include event links, dates, club, location, tags, calendar URL and UTC
retrieval time. Retain TBC and any cancellation wording. Null means unknown.
`latest_data` is the latest verified end date. The update date is unknown.
Quote the coverage warning. This is the single Coming Events table, with
no independent total. Listings may change and missing tags can hide matches.
Identical names, dates, places and clubs can have separate links. Preserve
both links and flag possible duplication. Include the count and names of
skipped rows from `meta.skipped_count` and `meta.skipped`. A filter with
no verified match when rows were skipped exits 6.
No match in a fully parsed calendar, unknown labels or a past search date exit 2.

[Orienteering NZ](https://www.orienteering.org.nz/events/) reserves all
rights. No open licence or commercial reuse grant was found. See
[the source notes](references/source-notes.md). JSON envelopes use
`scripts/provenance.py`. Offline checks are in `scripts/test_contract.py`
and live checks in `scripts/smoke_test.py`.

Orienteering NZ robots.txt does not disallow the event calendar.

A blank calendar body has no verified meaning. Report the calendar as unavailable (exit 6).

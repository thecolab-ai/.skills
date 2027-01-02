---
name: adelaide-entertainment-centre
description: "Search Adelaide Entertainment Centre events in South Australia by date, artist, team or room. Returns Arena and Theatre listing dates and official links. Excludes door times, prices, seat availability and other venues."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.place: "adelaide"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Adelaide Entertainment Centre"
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
  thecolab.source_url: "https://www.adelaideentertainmentcentre.com.au/events/"
  thecolab.allowed_domains: "www.adelaideentertainmentcentre.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Adelaide Entertainment Centre

Look up the [venue calendar](https://www.adelaideentertainmentcentre.com.au/events/) from this directory with Python 3.10+ and Australia/Adelaide time zone data.

```bash
python3 scripts/cli.py --find 36ers --json
python3 scripts/cli.py --date 2027-07-17
python3 scripts/cli.py --room Theatre --json
python3 scripts/cli.py --find "Ice Hockey" --room Arena --json
```

With no filters return every event card. Combine a case-insensitive title substring, local date and room (Arena or Theatre). Title matching also accepts connections written as “and” or “&” and initials without full stops. Dates are inclusive calendar spans in Adelaide (ACST or ACDT). A range can include days without sessions. The board may retain past events. Check the linked event for schedules or changes.

Cite the published label, result URL and UTC retrieval time. The calendar update date is unknown. For the first matching single-day card without a room, the skill also checks the event page. Cite `room_source_url` and `detail_label` when supplied. A null room is unverified. A room filter counts otherwise matching cards with unknown rooms as skipped. Quote returned and listed counts, and if partial, identify the skipped events. A failed search with unreadable cards exits 6.

Copyright Adelaide Entertainment Centre. No open reuse licence or commercial-use grant identified on the [event listing](https://www.adelaideentertainmentcentre.com.au/events/). Check permission before republication. [Conditions of entry](https://www.adelaideentertainmentcentre.com.au/conditions-of-entry/) concern venue attendance. See [source notes](references/source-notes.md).

A blank event grid or an unsuccessful search with missing room details that could affect the match exits 6. Future dates remain unknown.

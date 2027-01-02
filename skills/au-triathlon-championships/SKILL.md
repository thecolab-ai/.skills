---
name: au-triathlon-championships
description: "Look up Australian age group triathlon and multisport championship race dates, disciplines and venues. Covers AusTriathlon national and ACT, NT, QLD, SA, TAS and VIC series cards. No entries, rankings, eligibility or live race status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "AusTriathlon"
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
  thecolab.source_url: "https://www.triathlon.org.au/aus-championships/"
  thecolab.allowed_domains: "www.triathlon.org.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# AusTriathlon championships

Run from the skill folder. Select national for the [age group championships](https://www.triathlon.org.au/aus-championships/)
or act, nt, qld, sa, tas or vic for a [state series](https://www.triathlon.org.au/events/state-championships/).
NSW and WA state series link elsewhere. Match part of the discipline or
event details ignoring case. For disciplines such as `sprint triathlon`,
“Distance” is optional and “sprint triathlon” excludes supersprint.
For the original substring search, use `--substring` in place of
`--match`. For example, `nt --substring "sprint triathlon"` includes
both Sprint and Supersprint Triathlon. Omit the filter for the entire series.

~~~bash
python3 scripts/cli.py national --match Townsville
python3 scripts/cli.py sa --json
~~~

Give the published season, date label, discipline and event details.
Dates are local to the venue. No start times appear. Preserve TBC and TBA
as unknowns. Quote `series_qualification` only as a statement about the
national series. It gives no individual eligibility or qualifying year.
Keep separate disciplines on the same day. The page includes
past races. Never infer eligibility, entries, results, qualifiers from
missing labels, or whether the race will go ahead. AusTriathlon says
private organisers host the events and the calendar may change, including
dates, distances or cancellations.

Include the page URL, page modification timestamp, UTC retrieval time and
returned count out of all cards in that series. Each page is unpaged.
Report partial answers with skipped cards, conflicting event counts and
dates out of sequence. Do not silently correct a year. No match or invalid
input exits 2, access refusal 4, network error 5 and an unverifiable or
inconclusive calendar 6. Past seasons carry a warning.

© AusTriathlon Ltd. All rights reserved. No open licence for reuse or
commercial use identified. See the [privacy policy](https://www.triathlon.org.au/privacy/)
and [source notes](references/source-notes.md).

A series without readable race cards cannot be verified and exits 6.

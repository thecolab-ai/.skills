---
name: franz-josef-glacier-guides
description: "Look up New Zealand Franz Josef Glacier Guides day tour prices, validity dates, departure and check-in details, total durations and group requirements. Covers Glacier Landing (Encounter), Heli Hike, Glacier Adventure and Heli Ice Climb. Excludes availability, suitability, private tours and Queenstown packages."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "west-coast"
  thecolab.place: "franz-josef"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Franz Josef Glacier Guides"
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
  thecolab.source_url: "https://www.franzjosefglacier.com/choose-your-experience/"
  thecolab.allowed_domains: "www.franzjosefglacier.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Franz Josef Glacier Guides

Run from this directory. Choose one of four [day tours](https://www.franzjosefglacier.com/choose-your-experience/).
Use a short code or quoted tour name such as "Glacier Encounter" or "Heli Hike".

```bash
python3 scripts/cli.py hike
python3 scripts/cli.py landing --json
python3 scripts/cli.py adventure --json
python3 scripts/cli.py climb --json
```

- `landing` is Glacier Landing on the operator's Glacier Encounter URL.
  Daily departures in summer do not specify a clock time. The other choices
  are Glacier Heli Hike, Glacier Adventure and Glacier Heli Ice Climb.
- Preserve the adult or child label, fare conditions, NZD amount and GST
  statement. Quote the valid-until date (`meta.latest_data`), both source
  links and UTC retrieval time. No fare start date or last edit is inferred.
- Give the departure wording with its season or on-demand qualifier, check-in
  details and full duration. Clocks are assumed local to Franz Josef
  (Pacific/Auckland, NZST or NZDT). The climb page uses both departure and
  briefing for the same time. Do not promise a takeoff time.
- Keep group size and reconfirmation notes separate from the guide ratio.
  An empty group list means unknown. Carry through the paying adult rule
  and warnings about conflicting exact-age wording. No assessment of age,
  size, health, fitness or suitability. The operator sets additional restrictions.
- Keep check-in to finish separate from published ice time. When
  `faq_ice_time` and `itinerary_ice_time` differ, give both with their labels.
  Neither is guaranteed. Null values mean unknown, including for `food`.
- No live seats, status, cancellations, bookings or overnight experiences.

© Ngāi Tahu Tourism. The [operator terms](https://www.franzjosefglacier.com/terms-and-conditions/)
restrict use of guide-supplied photos and video to personal, non-commercial
use. No media fetched. No open licence for the site identified. Check
permissions before redistribution or commercial reuse.

See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` live.

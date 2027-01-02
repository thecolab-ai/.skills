---
name: wellington-hnry-stadium
description: "Search the Hnry Stadium (formerly Sky Stadium) calendar in Wellington, New Zealand, and check event dates, gate opening, kick-off and show times in the venue’s Key timings section. No ticket availability, bookings or live event status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.place: "wellington"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Wellington Regional Stadium Trust"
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
  thecolab.source_url: "https://www.hnrystadium.co.nz/events"
  thecolab.allowed_domains: "www.hnrystadium.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Wellington Hnry Stadium

Run `scripts/cli.py` for personal reference. List the visible calendar or
filter by a case-insensitive title substring. Use the exact returned ID
with `--event` for the full date and the venue's Key timings, when published.

```bash
python3 skills/wellington-hnry-stadium/scripts/cli.py --json
python3 skills/wellington-hnry-stadium/scripts/cli.py --search Phoenix
python3 skills/wellington-hnry-stadium/scripts/cli.py --event wellington-phoenix-v-newcastle-jets --json
python3 skills/wellington-hnry-stadium/scripts/cli.py --event race-of-champions
```

- The [calendar](https://www.hnrystadium.co.nz/events) omits years. Never infer
  a year or future status from a card. Distinct dates can have identical
  titles. Match the ID and date before quoting details.
- Keep each day's lines together. Times are local to Wellington
  (Pacific/Auckland, NZST or NZDT). Unknown Key timings mean no usable
  section was found. Other event text is outside this lookup.
- Include the event link and UTC retrieval time. There is no publication
  timestamp or overall event total. The visible calendar may be incomplete
  and schedules can change. No ticket, parking or booking actions.
- The [venue terms](https://www.hnrystadium.co.nz/terms-and-conditions)
  permit personal reference. Further use, copying, reproduction, publication,
  storage, alteration or transmission requires prior written approval from
  Wellington Regional Stadium Trust Inc. unless the Copyright Act 1994 permits it.
  No commercial reuse permission is assumed.

See [source notes](references/source-notes.md) for parsing and errors.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live
check. JSON results use `scripts/provenance.py`.

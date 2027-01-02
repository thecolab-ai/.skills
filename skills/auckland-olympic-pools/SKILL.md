---
name: auckland-olympic-pools
description: "Check The Olympic Pools in Newmarket, Auckland, New Zealand for the 50 m pool’s recurring lane reservations, open lane counts, learner pool timetable and holiday closures. Includes overlapping schedule entries. No live occupancy or guaranteed access."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "The Olympic Pools and Fitness Centre"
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
  thecolab.source_url: "https://theolympic.co.nz/lane-space-and-availability/"
  thecolab.allowed_domains: "theolympic.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The Olympic, Newmarket

Run from the skill folder. The lookup covers the 50 m and learners pools at
77 Broadway, Auckland.

```bash
python3 scripts/cli.py --json
```

- **Check `meta.holiday_schedule` first.** Quote any pool closure alongside
  facility hours. Read both the dated entries and the separate highlights
  for facilities such as the spa and toddlers’ pool. Use holiday dates only in the stated summer. If the
  schedule is null, report that holiday closures are unknown even if weekly rows are available. Times are local to Auckland.
- Report all matching recurring entries, including day labels. Monday,
  Wednesday and Friday mornings have overlapping windows with different
  counts. Keep both when verified. Report skipped periods by name as
  unknown even if another window overlaps. Never promise a lane. The pool
  closes to swimmers 15 minutes before the facility closes.
- For unlisted times, quote the general rule in `meta.outside_reservations`
  only when present and only within operating hours. The Sunday morning
  label conflicts with a later Sunday reservation. Include both.
- Read `meta.learners_pool.entries` separately. Report skipped learner
  periods and holiday rows as unknown. School holidays and busy periods
  can change lesson blocks.
- Cite the source links, season when present, UTC retrieval times and
  coverage warning. The weekly listing is undated. Neither page has an
  independent total. No booking, live occupancy or guaranteed access.

[The Olympic](https://theolympic.co.nz/lane-space-and-availability/) links
its [holiday hours](https://theolympic.co.nz/holiday-hours/) and
[privacy policy](https://theolympic.co.nz/privacy-policy/). No open licence
is stated. [Robots.txt](https://theolympic.co.nz/robots.txt) signals reference
use and no AI training. For named crawlers including GPTBot, robots.txt
disallows automated access to this path. Check that your use is allowed.

See `references/source-notes.md` for parsing limits. `scripts/provenance.py`
supplies the JSON envelope. `scripts/test_contract.py` runs offline and
`scripts/smoke_test.py` checks fixtures and live access.

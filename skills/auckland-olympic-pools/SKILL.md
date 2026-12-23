---
name: auckland-olympic-pools
description: "Check The Olympic Pools in Newmarket, Auckland, New Zealand for the 50 m pool’s recurring lane reservations, open lane counts and holiday closure wording. Includes overlapping schedule entries. No live occupancy or guaranteed access."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "events-and-media"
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
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The Olympic, Newmarket

Run from the skill folder on a home connection. This site refused the
cloud server during verification. The lookup covers one 50 m pool at
77 Broadway, Auckland.

```bash
python3 scripts/cli.py --json
```

- **Check `meta.holiday_schedule` first.** Quote any pool closure alongside
  facility hours. Use holiday dates only in the stated summer. If the
  schedule is null, exceptions are unknown. Times are local to Auckland.
- Report all matching recurring entries, including day labels. Monday,
  Wednesday and Friday mornings have overlapping windows with different
  counts. Keep both. Never combine counts or promise a lane. The pool
  closes to swimmers 15 minutes before the facility closes.
- Cite the source links, season when present, UTC retrieval times and
  coverage warning. The weekly listing is undated. Neither page has an
  independent total. No booking, live occupancy, learner pool timetable
  or confirmation of access outside listed periods.

[The Olympic](https://theolympic.co.nz/lane-space-and-availability/) links
its [holiday hours](https://theolympic.co.nz/holiday-hours/) and
[privacy policy](https://theolympic.co.nz/privacy-policy/). No open licence
is stated. [Robots.txt](https://theolympic.co.nz/robots.txt) signals reference
use and no AI training. For named crawlers including GPTBot, robots.txt
disallows automated access to this path. Check that your use is allowed.

See `references/source-notes.md` for parsing limits. `scripts/provenance.py`
supplies the JSON envelope. `scripts/test_contract.py` runs offline and
`scripts/smoke_test.py` checks fixtures and live access.

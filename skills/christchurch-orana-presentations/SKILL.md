---
name: christchurch-orana-presentations
description: "Look up Christchurch, New Zealand Orana Wildlife Park’s published week of animal presentations, keeper talks and hand feed opportunities, with park announcements, regular hours and last admission. Excludes prices, encounters, bookings and live animal availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Orana Wildlife Park"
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
  thecolab.source_url: "https://www.oranawildlifepark.co.nz/animal-presentations/"
  thecolab.allowed_domains: "www.oranawildlifepark.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Orana Wildlife Park presentations

Read [Orana’s published week](https://www.oranawildlifepark.co.nz/animal-presentations/) in Christchurch, New Zealand. Run from this skill directory.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py
```

Lead with any closure or disruption in `meta.announcements`. A closure overrides
regular hours and the timetable. Preserve “at least” and other uncertainty about
reopening. A missing announcement does not confirm the park is open.

Give the date, local time label and presentation name together. Labels use
the park's daytime 12-hour clock in Pacific/Auckland. Keep the asterisk
for hand feed opportunities. The schedule includes earlier days in the published week.
Exclude the undated General Schedule. A blank date means no verified entries.
Regular hours exclude Christmas Day. Animal participation can vary, and
listings do not confirm a session will run.

Include week dates, UTC retrieval, park hours, last admission and skipped
entries. The script checks the seven columns against the embedded timetable.
Report partial coverage explicitly. Warn if the published week has ended. Different hours or
unverified dates give an error. No admission prices, paid encounters,
bookings or live status.

[Conditions of entry](https://www.oranawildlifepark.co.nz/conditions-of-entry)
allow service and experience changes. Commercial and charity activities,
professional photography and filming require prior written consent. Product
designs, images and branding require permission. No open data licence found.
Only public timetable, hours and announcement text are read.

See `references/source-notes.md`, `scripts/test_contract.py` for offline checks
and `scripts/smoke_test.py` for a live check.

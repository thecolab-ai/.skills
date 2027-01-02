---
name: nz-tukino-snow-report
description: "Read the latest snow report for Tukino Skifield on the eastern side of Mt Ruapehu, New Zealand. Use for: is Tukino open, are the Whangaehu, Aorangi or Banana Gully rope tows running, snow base and latest snowfall, is the Tukino Access Road open, is it 4WD only, is the gate locked. Not Whakapapa or Turoa, not a weather or avalanche forecast, not passes or lodge bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "recreation"
  thecolab.source_owner: "Tukino Mountain Clubs Association"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://tukino.frenchsta.gg/"
  thecolab.allowed_domains: "tukino.frenchsta.gg,www.tukino.org"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tukino snow report

Reads the XML report that fills in the official [Tukino snow report page](https://www.tukino.org/snow-report).

```bash
python3 skills/nz-tukino-snow-report/scripts/cli.py
python3 skills/nz-tukino-snow-report/scripts/cli.py --json
```

There is one field and one report, so there are no other options.

## Reading the answer

- **Say when the report was written.** `reported_local` is the printed New Zealand date and time. It has no time zone, but matched the New Zealand clock, daylight saving included, when checked. If the time is missing, only the date is given. `age_days` counts calendar days. The last report of the season stays up until the next winter, and `meta.warnings` says so when it is more than a day old.
- **Give `road.detail` with `road.label`.** The road can read "Open (4WD)" while the detail says the gate is locked.
- `tows` holds the rope tows. `other_facilities` holds the shop, cat skiing and so on, each with its published group.
- Snow is in centimetres and temperature in degrees Celsius. `null` means not reported, never zero.
- `weather` is what was seen when the report was written. It is not a forecast.
- `left_out` counts sentences where an email address or phone number was taken out, and avalanche sentences that were dropped. The road wording keeps any avalanche mention, as it may be the reason for a closure. Send people to the report page for those, including how to borrow a gate key.
- `meta.partial` is true when something in the report could not be read. `skipped` names it.

This does not say whether the road is safe to drive or whether anyone may enter.

## Terms

No reuse licence and no ban on automated reading was found. The club's [terms for field users](https://www.tukino.org/s/Terms-and-Conditions-for-all-users-of-Tukino-Skifield-2017-Season.pdf) cover passes and driving on the access road. Credit Tukino and link to the report page. See [source notes](references/source-notes.md).

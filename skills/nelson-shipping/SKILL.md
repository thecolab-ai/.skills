---
name: nelson-shipping
description: "Look up Port Nelson shipping in New Zealand by vessel, with ships listed in port, due to arrive or recently departed, local dates and times, berths, purposes and operator codes. No live positions, navigation or cargo cutoffs."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Port Nelson"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.portnelson.co.nz/port-users/shipping-schedule/"
  thecolab.allowed_domains: "www.portnelson.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Nelson shipping

Run from the skill folder to read one tab of [Port Nelson's schedule](https://www.portnelson.co.nz/port-users/shipping-schedule/).

```sh
python3 scripts/cli.py in-port --json
python3 scripts/cli.py arriving --json
python3 scripts/cli.py departed --json
```

This site sometimes refuses cloud servers. Run it from a home connection if blocked.

Add `--vessel TEXT` for a case-insensitive name substring. Keep separate calls
by the same vessel. The tabs correspond to In Port, Due to arrive and Last
30 days. Arrivals are estimates only on the arriving tab. Departures are
estimates except on departed. Treat these as published lists. An overdue
estimate does not establish a ship's position, arrival or departure.

- Keep source dates and times as displayed to the minute. The site gives
  no UTC offset. Port local time (Pacific/Auckland) is assumed. The repeated
  hour at daylight saving changeover is ambiguous.
- Report port berth and operator codes verbatim. `imo_as_listed` is unverified
  and sometimes short or a placeholder. Blank source fields become null.
- JSON metadata gives source URLs, UTC retrieval, unknown update time,
  total tab size, pages, paging completeness and count after filtering.
  A stale schedule is possible. No navigation, vessel tracking, historical
  archive, cargo acceptance times or bookings.
- Exit 2 means invalid input or no match, 4 blocked or limited access,
  5 an upstream error and 6 changed or incomplete data, including an
  empty tab. Never report that the port is empty from an error.

[Port Nelson terms of use §3](https://www.portnelson.co.nz/privacy-policy/)
allow personal non-commercial use with acknowledgment. Keep intellectual
property notices, avoid misleading use and obtain permission for other use of
trademarks. [robots.txt](https://www.portnelson.co.nz/robots.txt) specifies
`search=yes,ai-train=no,use=reference` and lists /umbraco/ as disallowed.
Under this rule, robots.txt disallows automated access to this path; check that your use is allowed.
See [source notes](references/source-notes.md).

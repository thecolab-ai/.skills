---
name: au-aramex-delays
description: "Check Aramex Australia parcel delivery delays by postcode, suburb or state. Returns listed days delayed, regional franchise, comments and network update time. Excludes tracking, delivery promises and transit estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Aramex Australia"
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
  thecolab.source_url: "https://www.aramex.com.au/our-services/network-service-updates/"
  thecolab.allowed_domains: "www.aramex.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Aramex Australia network delays

Read [Network Service Updates](https://www.aramex.com.au/our-services/network-service-updates/)
for all listed rows, or combine a four-digit postcode, an exact suburb
name and a state or territory name or abbreviation. Preserve leading zeroes. Examples can
stop matching as affected areas change.

```bash
python3 skills/au-aramex-delays/scripts/cli.py --postcode 4655 --json
python3 skills/au-aramex-delays/scripts/cli.py --suburb "East Bowral" --state NSW
```

- Report the exact locality, RF code and name, days delayed and comments.
  If `conflicting_days` is true, show every value and state that they
  conflict. Do not select one, combine delays or calculate a delivery date.
- Quote the source URL, `updated_as_printed` and UTC retrieval time.
  `latest_data` is the network update date. The time zone and whether
  days are business or calendar days are unspecified. These are area
  notices. An absent row cannot establish an individual parcel's status.
- `total` counts matching rows among `listed_rows` in one unpaged table.
  A suburb may appear more than once. Exit 2 means invalid input or no
  match, 4 blocked or rate limited, 5 network failure and 6 changed,
  inconsistent or future update. Two intact header-only tables with the
  unhidden no-delays panel return an empty list and an unknown-status
  warning. A hidden panel alone cannot verify an empty board.
  Report warnings for skipped rows and updates over seven days old.
  `skipped_count` and `skipped` identify unreadable listings. A miss
  with unreadable rows exits 6.

[Aramex Australia website terms](https://www.aramex.com.au/terms-and-conditions/website-terms-of-use/)
claim copyright and other intellectual property, disclaim warranties and
permit links subject to keeping them current and possible withdrawal.
No open licence or commercial reuse grant found.
See [source notes](references/source-notes.md).

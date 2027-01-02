---
name: nz-club-tournaments
description: "Check the public Clubs New Zealand tournament calendar by sport, day or listed club for members, including golf, bowls, 8-ball, fishing and snooker. No registration, venue confirmation, private member data or results."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Clubs New Zealand"
  thecolab.source_type: "mixed"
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
  thecolab.source_url: "https://www.clubsnz.org.nz/tournaments"
  thecolab.allowed_domains: "www.clubsnz.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Clubs New Zealand tournaments

For the benefit of Clubs New Zealand members and their individual members
only. No personal gain or resale. Search the [public tournament calendar](https://www.clubsnz.org.nz/tournaments)
from the repository root.

```bash
python3 skills/nz-club-tournaments/scripts/cli.py --sport golf
python3 skills/nz-club-tournaments/scripts/cli.py --on 2027-03-28 --sport indoor-bowls --json
python3 skills/nz-club-tournaments/scripts/cli.py --club "Gore District"
```

Choose at least one filter. Use a sport label from the listing URL such
as `8-ball`, `snooker` or `outdoor-bowls`, part of a club name or a day
within the published tournament dates. Dates include both endpoints and
use Pacific/Auckland time. Only current and future tournaments appear.
Examples depend on current listings.

Keep the published title, dates and listed club together. Link to the
individual listing. The club name alone does not establish a playing venue,
entry eligibility, opening functions, registration dates or live status.

JSON has `results` and `meta` with source URL, UTC retrieval time, unique
listed and returned counts and latest matching tournament end date
(`latest_data`). The main calendar fits on one page. Other club events and
revision dates are unknown. Empty or invalid filters and missing matches
exit 2, blocks 4, network failures 5 and changed or stale data 6.

© Clubs New Zealand. [Terms and copyright](https://www.clubsnz.org.nz/legal-information)
allow unchanged Clubs New Zealand work with acknowledgement and disclaimers,
without sale or inappropriate or misleading use. Respect moral rights.
Third-party material requires separate permission. See [source notes](references/source-notes.md).

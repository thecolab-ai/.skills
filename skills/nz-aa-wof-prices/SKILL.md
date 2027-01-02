---
name: nz-aa-wof-prices
description: "Look up AA Warrant of Fitness (WoF) fees in New Zealand for members and non-members, light vehicles, trailers and motorcycles, including reinspection charges, the Wānaka premium and drive-in or bookable branches. No appointments, specific quotes or vehicle eligibility."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "New Zealand Automobile Association"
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
  thecolab.source_url: "https://www.aa.co.nz/cars/maintenance/wof/"
  thecolab.allowed_domains: "www.aa.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# AA Warrant of Fitness fees

Read [AA WoF inspection prices](https://www.aa.co.nz/cars/maintenance/wof/).
Run in the skill folder with Python 3.10+ and the repository library.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --location Hornby
python3 scripts/cli.py --location Wānaka --json
python3 scripts/cli.py --location "Mount Maunganui"
```

The full table has three standard vehicle categories. Give the
member and non-member figures in NZD, the light vehicle premium note,
service restrictions and AA Approved Repairer exceptions together.
Keep the trailer wording. Never estimate a missing price or add a premium.
The table is undated. Include the source URL and UTC retrieval time.
For rechecks, quote the conditions and subsequent charge together from
`meta.reinspection_note`. Null means the FAQ terms couldn't be verified.
Report `meta.warning` on partial answers, including any skipped categories
or branches. A missing fee is unknown.

The optional location substring matches a branch or its area label,
ignoring case, apostrophes and macrons. Dashes count as spaces, and
Mount and Mt match. `meta.locations` keeps the AA's drive-in and
bookable lists separate. Area labels vary between the two. A match does
not establish which vehicle types a branch accepts, its exact price or
appointment availability. An unmatched location exits 2, or 6 if branches were skipped. Use the supplied
location links for reference only. Unverified links are null. A partial
result names affected branches in the warning. No bookings or WoF due dates.

The [AA website terms](https://www.aa.co.nz/site-info/terms-and-conditions/website/)
limit viewing, downloading and printing to personal non-commercial use.
Commercial use requires prior written consent from AA. Content belongs
to AA or its licensors. See [source notes](references/source-notes.md).

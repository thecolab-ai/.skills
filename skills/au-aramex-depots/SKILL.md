---
name: au-aramex-depots
description: "Find an Aramex Australia depot by name or contact label and read its phone number, address, ordinary trading hours and public holiday notes. No parcel tracking, collection approval, holiday exceptions or live opening checks."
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
  thecolab.source_url: "https://www.aramex.com.au/contact-us/aramex-depot/"
  thecolab.allowed_domains: "www.aramex.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Aramex Australia depots

Read the [depot directory](https://www.aramex.com.au/contact-us/aramex-depot/)
or look up the regular hours and address of one named depot.

```bash
python3 skills/au-aramex-depots/scripts/cli.py
python3 skills/au-aramex-depots/scripts/cli.py Riverina
python3 skills/au-aramex-depots/scripts/cli.py Mackay --json
python3 skills/au-aramex-depots/scripts/cli.py Rockhampton --json
```

- Omit the name to list published names, states and links. Match the
  full depot name or published contact label, with or without “depot”.
  The trading name can differ from the
  suburb. Keep the directory name and the detail page’s
  `contact_label` together. Capricorn Coast is listed as Rockhampton
  on its contact page. Ballarat and Dandenong are sub-depots.
  All matches from one unpaged list are returned. A named lookup
  also reads the depot's own page. Report `phone` as printed when available.
- Keep the regular hours and any weekend and public holiday rows
  together. Times are local to the depot. NSW, ACT, Victoria, Tasmania
  and SA observe daylight saving. Queensland and WA have fixed offsets.
  Unlisted days are unknown. See the operator's separate
  [Christmas key dates](https://www.aramex.com.au/contact-us/christmas-key-dates/).
- Report the page URL and UTC retrieval time. No update date found.
  These hours cannot establish current opening or whether the depot
  accepts collections or drop-offs.
- If the state lists and footer agree, an empty state or directory
  carries a warning. Coverage is unknown. A mismatch exits 6.
  Report any skipped directory links or hours rows. A lookup miss
  with skipped links exits 6.
  Invalid input or a miss in a populated directory exits 2, blocked or limited 4, network
  failure 5 and changed directory, address or hours 6.

[Aramex Australia website terms](https://www.aramex.com.au/terms-and-conditions/website-terms-of-use/)
claim copyright and other intellectual property, disclaim warranties and
permit links subject to keeping them current and possible withdrawal.
No open licence or commercial reuse grant found.
See [source notes](references/source-notes.md).

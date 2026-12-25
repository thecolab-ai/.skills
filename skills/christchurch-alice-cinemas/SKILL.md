---
name: christchurch-alice-cinemas
description: "Check film session times at Alice Cinemas in Christchurch, New Zealand, today or tomorrow. Return local dates, titles, classification labels, classification notes and film links. No ticketing, prices, seat availability or full-week schedule."
license: MIT
compatibility: "Requires Python 3.10+ with network access for live data"
metadata:
  thecolab.category: "events-and-media"
  thecolab.source_owner: "Alice Cinemas (Curiouser and Curiouser Ltd)"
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
  thecolab.source_url: "https://alice.co.nz/"
  thecolab.allowed_domains: "alice.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch Alice Cinemas

From this folder, read one day on the [Alice homepage](https://alice.co.nz/).

```sh
python3 scripts/cli.py today
python3 scripts/cli.py today --json
```

Use `tomorrow` for the next local day. Add `--title` and part of a title
to filter, ignoring case. Return the date, local 24-hour time
(Pacific/Auckland), film link, source and UTC retrieval time. The programme
can include earlier sessions. Classification codes and notes reflect Alice’s
badges. Keep TBC as unconfirmed and missing notes as unknown. Do not infer
suitability, tickets, prices or seats. If the cinema has no listings for a day,
report that times are unavailable. This cannot establish that the cinema is closed.

Alice reserves all rights. The [terms and conditions](https://alice.co.nz/terms-and-conditions/)
cover purchases and restrict resale and promotional use of products and
services. No open licence or commercial reuse grant for listings was found.
Link to the programme and check permissions before reuse.
See [source notes](references/source-notes.md).

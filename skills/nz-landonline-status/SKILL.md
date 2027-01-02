---
name: nz-landonline-status
description: "Read LINZ's published notices about Landonline outages, planned maintenance and holiday closures in New Zealand. Use for: is Landonline down or closed, when is Landonline back, when does it reopen after Christmas, is land record search unavailable, what are Landonline's normal hours. Reads announcements only: it cannot test whether Landonline is working, and does not cover fees, processing times, known bugs or land records themselves."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "property"
  thecolab.source_owner: "Toitū Te Whenua Land Information New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.linz.govt.nz/products-services/landonline"
  thecolab.allowed_domains: "www.linz.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Landonline outage notices

Reads the notices on the LINZ [Landonline page](https://www.linz.govt.nz/products-services/landonline), where LINZ says planned outages are announced.

```bash
python3 skills/nz-landonline-status/scripts/cli.py
python3 skills/nz-landonline-status/scripts/cli.py --json
```

## Reading the answer

- **No notice is not proof that Landonline is up.** It means LINZ has announced nothing on this page. Say it that way. An unplanned fault may not be listed.
- Quote `wording`. The same notice often appears several times on the page. It is returned once, and `shown_in` lists the places.
- `starts` and `ends` are read from the wording and are New Zealand time with the daylight saving offset. They are null when the wording gives no full date, such as "over the holiday period". Do not fill them in yourself.
- `phase` compares those times with now: `in progress`, `upcoming`, `finished`, or null when there are no dates or the wording says the outage was cancelled, moved or resolved.
- Every message in LINZ's Message centre is returned. `about_availability` is false when it does not mention an outage, closure or fault.
- `meta.normal_hours` and `meta.special_hours` hold the page's opening hours as written.
- The page has no publication or update date, so `meta.page_date` is null. Say when it was read.
- `meta.partial` is true when part of the page could not be read.

For faults already logged, link to [Known issues and new releases](https://www.linz.govt.nz/guidance/landonline-support/known-issues-and-new-releases). This skill does not read it, log in, or search land records.

LINZ sometimes sends an empty reply to cloud servers. The skill then exits 4. Try again later or from a home connection.

## Terms

Contains data from Toitū Te Whenua Land Information New Zealand, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise specified ([copyright](https://www.linz.govt.nz/copyright)). Keep the credit. See [source notes](references/source-notes.md).

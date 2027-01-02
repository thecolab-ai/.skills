---
name: brisbane-qagoma-exhibitions
description: "Find current and upcoming exhibitions at Queensland Art Gallery (QAG) and Gallery of Modern Art (GOMA) in Brisbane, Australia. Read the advertised dates, venue, free or ticket label and official exhibition link. No availability, ticket prices or opening hours."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Queensland Art Gallery | Gallery of Modern Art"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.qagoma.qld.gov.au/whats-on/exhibitions"
  thecolab.allowed_domains: "www.qagoma.qld.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane QAGOMA exhibitions

For private research and study, read the
[exhibition listings](https://www.qagoma.qld.gov.au/whats-on/exhibitions)
from the skill folder.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --venue QAG --json
python3 scripts/cli.py --venue GOMA --search Henson
```

QAG means Queensland Art Gallery and GOMA means Gallery of Modern Art.
Both short and full venue names work. The optional filters ignore case,
accents, quotes and dash styles. Search matches any part of the title or
subtitle and tolerates omitted commas and colons. JSON retains the combined
`title` and identifies the `subtitle` separately when marked up. Include
the venue, advertised dates, admission label, exhibition link and UTC retrieval time.

- Only the Current & Upcoming section is covered. Featured repeats,
  public art, past exhibitions and other events are excluded. The gallery
  gives no listing update date. Total counts the cards in this unpaged
  section and returned counts matches. Report any skipped cards from
  `meta.warning`. An unreadable card prevents verifying a negative search
  and that search exits 6.
- Dates are local to Brisbane, AEST (UTC+10). Permanent has no start
  or end date. A listed date range does not confirm opening on a
  particular day. Buy Tickets is a label, with price and availability
  unknown. Never follow ticket purchase links.
- Invalid input or no match exits 2, access limits 4, network failures 5
  and changed, incomplete or stale listings 6.

© QAGOMA and other rights holders. The [copyright notice](https://www.qagoma.qld.gov.au/copyright/)
allows private research and study and research and study under section 40
of the Copyright Act 1968 unless otherwise stated. Other uses, including
commercial reuse, require written consent from QAGOMA and relevant rights
holders. Do not reproduce images. See [source notes](references/source-notes.md).

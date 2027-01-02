---
name: hamilton-arts-festival
description: "Look up Hamilton Arts Festival 2027 events in New Zealand by day, title, category or a performer or topic mentioned in a description. Includes HamLit and the Festival Hub. No show times, venue confirmation or ticket availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.place: "hamilton"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Hamilton Arts Festival"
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
  thecolab.source_url: "https://hamiltonartsfestival.co.nz/events-2027"
  thecolab.allowed_domains: "hamiltonartsfestival.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hamilton Arts Festival 2027

Search the [organiser's lineup](https://hamiltonartsfestival.co.nz/events-2027)
from the repository root.

```bash
python3 skills/hamilton-arts-festival/scripts/cli.py --on 2027-02-21 --category HamLit
python3 skills/hamilton-arts-festival/scripts/cli.py --title Hikoi --json
python3 skills/hamilton-arts-festival/scripts/cli.py --title 'Festival Hub' --json
python3 skills/hamilton-arts-festival/scripts/cli.py --search 'Kim Hill' --on 2027-02-20 --json
```

Omit filters for the full listing. Use `--title` for a title fragment,
`--category` for the exact printed category and `--search` for a phrase
in the title or description. Filters combine and ignore case, macrons,
quote marks and dash styles. Descriptions can mention artists or places
without confirming the full cast or venue. The site's
filter menu includes options with no visible category on matching cards.
Use only printed card categories. A blank category or a placeholder link
returns null. Never assume a show is free or available.

`--on` matches one specific Pacific/Auckland date. Return all listed days
for each match. There can be gaps, including days between performances
of the same show. Preserve any printed flag and the source link. External
links are unverified and the skill never follows them.

If a summary is missing or unreadable, `description` is null. The title,
category and dates remain usable. A `--search` match in the title still
counts. Otherwise a missing summary on a candidate counts as a skipped
card and prevents a definitive no-match answer.

Report the edition, dates, warning and UTC retrieval time. JSON includes
`meta.listed` and `meta.returned` event counts. Report `meta.skipped_count`
and `meta.skipped` for unreadable cards. Only a complete lineup supports a
no-match answer, a last event date (`meta.latest_data`) or a historical flag.
Publication date is unknown. An advertised zero with a clear lineup exits 0. A filter miss on a populated lineup or invalid input exits 2,
network failures 4 or 5, and changed pages or a count mismatch 6.

© Hamilton Arts Festival. The [site](https://hamiltonartsfestival.co.nz/)
links a [privacy policy](https://hamiltonartsfestival.co.nz/privacy-policy)
and [ticket conditions](https://hamiltonartsfestival.co.nz/key-info).
No open licence found. Attribute the festival and link to its programme.
See [source notes](references/source-notes.md).

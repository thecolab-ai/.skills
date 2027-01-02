---
name: nz-supreme-court-hearings
description: "Check New Zealand Supreme Court hearing dates by case number or month on the official upcoming cases calendar. Includes shared hearing dates and flags conflicting numbers. No names, judgments, daily start times or other courts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Courts of New Zealand"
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
  thecolab.source_url: "https://www.courtsofnz.govt.nz/going-to-court/calendar/supreme-court"
  thecolab.allowed_domains: "www.courtsofnz.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Supreme Court hearing dates

Read the Courts of New Zealand [upcoming cases calendar](https://www.courtsofnz.govt.nz/going-to-court/calendar/supreme-court).
Run from this skill folder.

~~~sh
python3 scripts/cli.py --json
python3 scripts/cli.py --month 2027-04
python3 scripts/cli.py --case "SC 47/2026" --json
~~~

Both filters are optional and intersect. Use the hearing month and the
case number including SC and its filing year. Compact numbers such as
`sc47/2026` and spaces around the slash work. These examples age out as
the Court changes the page. Report partial coverage, including blank months
and the count and identifiers of skipped entries. A calendar with only blank months
or a miss on a partial calendar exits 6. A miss on a complete calendar exits 2
and cannot establish whether a hearing will take place.

- Keep the printed hearing wording with the New Zealand dates
  (Pacific/Auckland). The interval is a listing, with no confirmation of
  sitting times or individual days. Multiple cases may share a heading.
- If the field and the link text disagree, either number finds that row.
  Report both labels as unconfirmed. A null `case_number` means the
  source conflicts. Never select one of the numbers as definitive.
- Quote the page's latest update, UTC retrieval time, source URL and
  warnings. Freshness is unknown. Check for changes and any publication
  restrictions on the original before relying on or sharing information.
  Report expired dates as past. Totals cover only this HTML calendar.
  No linked PDFs, party names, judgments or legal advice.
- Stop on blocked (4), unavailable (5) or changed calendar (6).

[Crown copyright](https://www.courtsofnz.govt.nz/utilities/copyright)
permits personal or in-house copying. Ask the Courts for permission for
other uses, including commercial. The [disclaimer](https://www.courtsofnz.govt.nz/utilities/disclaimer)
says the site can change without notice and information may be incomplete.
See [source notes](references/source-notes.md).

Robots.txt restricts search paths but does not disallow the hearings page.

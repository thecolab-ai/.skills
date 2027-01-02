---
name: auckland-island-direct
description: "Check Island Direct Auckland to Waiheke and return ferry timetables in New Zealand by departure port and published day group, plus fares, passes and ticket conditions. No Fullers360 or SeaLink, live alerts, date-specific service checks or booking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "transport"
  thecolab.source_owner: "Island Direct"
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
  thecolab.source_url: "https://islanddirect.co.nz/timetable/"
  thecolab.allowed_domains: "islanddirect.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Island Direct

From this skill folder, select a column of the
[Island Direct timetable](https://islanddirect.co.nz/timetable/) or look up
[tickets and passes](https://islanddirect.co.nz/fares/).

```bash
python3 scripts/cli.py times --from auckland --day tue-wed
python3 scripts/cli.py times --from waiheke --day saturday --json
python3 scripts/cli.py times --from Auckland --day Tuesday
python3 scripts/cli.py fares --json
python3 scripts/cli.py fares SuperGold
python3 scripts/cli.py fares "adult monthly pass"
python3 scripts/cli.py fares "child monthly pass"
```

- Use the departure port and published day group. Choose `monday`,
  `tue-wed`, `thu-fri`, `saturday` or `sun-holidays` (Sunday and public
  holidays). Single weekday names and abbreviations select the corresponding
  group. Use `public holiday` explicitly when applicable. The site header
  supplies `meta.auckland_terminal` when available. It describes the Auckland
  end only. Times are local to Auckland (Pacific/Auckland). The season
  comes from the linked PDF filename. Exact validity dates are unknown.
  Keep the printed order. A time after midnight at the end of a column
  has an uncertain calendar date. Confirm directly before travel.
- An optional phrase matches a ticket name, section or both in either order.
  Case, accents, quotes, dashes, age brackets and footnote stars are ignored
  in names. A marker alone, such as `"**"`, matches the literal marker.
  Prices are NZD including GST per the [terms](https://islanddirect.co.nz/terms-of-service/).
  A blank or dash means no price shown (`null`). Preserve FREE and $0,
  walk-up labels, footnotes and conditions. Check the full terms for card
  restrictions and refund rules. Do not infer eligibility or availability.
- `meta.total` counts departures in the column or matching fare rows.
  `listed` counts all fare rows. For a partial result, report `skipped_count`
  and `skipped`. Missing rows leave prices or departures unknown.
  The pages have no update date. Quote the
  source link, UTC retrieval time and warnings. No ticketing, cancellations
  feed, specific-date lookup or seat availability.
  See [source notes](references/source-notes.md).

© Island Direct. The [terms](https://islanddirect.co.nz/terms-of-service/)
prohibit copying or using the website or its content for a commercial
purpose. **Non-commercial use only.** MIT covers the code.

Island Direct’s robots.txt includes a site-wide crawl exclusion and blocks named agents including GPTBot. Its content signal permits reference use and excludes AI training.

Empty tables or a column without verifiable departures exit 6. Service remains unknown.

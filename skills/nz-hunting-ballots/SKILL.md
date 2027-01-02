---
name: nz-hunting-ballots
description: "Look up New Zealand DOC hunting ballot notices by area, including Blue Mountains and roar ballots. Read posted status, fees, dates, block counts and application figures where listed. No live vacancy checks, permits, applications or eligibility decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Department of Conservation"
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
  thecolab.source_url: "https://permits-licences.doc.govt.nz/"
  thecolab.allowed_domains: "permits-licences.doc.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# DOC hunting ballot notices

Use the [DOC permits and licences portal](https://permits-licences.doc.govt.nz/) for public notices. Omit the area to list ballot names, links and index block counts. A null `listed_blocks` means the index omits the count. The area notes may give it. Keep block counts separate from blocks/dates and vacancies. Select an area by a unique part of its name, ignoring case and macrons.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --area "Blue Mountains"
python3 scripts/cli.py --area "Wānaka" --json
python3 scripts/cli.py --area Molesworth --json
```

- Report `skipped_count` and `skipped` for any unverified area cards or notices.
- Keep each named draw separate. One area may have several notices, including closed ones. Give the exact posted status, dates and terms in `details`, the area notes, source link and UTC retrieval time. The page has no update date. Current status is unknown.
- Dates are assumed local to New Zealand (Pacific/Auckland). `listed_deadline_passed` compares the last application or leftover booking date with the local date. Null means no such deadline was listed. No cutoff hour is inferred.
- Application fees, bookings and permits are separate. Report the full fee wording including any GST and refund terms. Assume NZD. A free booking does not establish a free application.
- Vacancy counts, party limits and individual eligibility are unknown. A posted zero can be a placeholder, including on a card saying winners have been drawn. Never infer that a block is available or that someone can hunt. Do not follow transaction links, sign in or submit anything.

Credit the Department of Conservation. [Crown copyright](https://www.doc.govt.nz/footer-links/copyright/) applies under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise indicated. The notices are reformatted. DOC's [permit system terms](https://www.doc.govt.nz/permit-booking-system-terms-and-conditions) distinguish applying, winning, confirming a booking and holding a permit. See [source notes](references/source-notes.md).

A page with fee notes but no ballot notices exits 6. Applications and availability remain unknown.

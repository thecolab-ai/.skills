---
name: nelson-tasman-cycle-trails
description: "Check New Zealand Great Taste Trail and Coppermine Trail published distances, dog restrictions, riding time ranges, grades and Nelson Tasman Cycle Trail Trust notice text. Includes published detours and closures. No live conditions, route planning or safety assessment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "nelson,tasman"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Nelson Tasman Cycle Trail Trust"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://www.heartofbiking.org.nz/tasmans-great-taste-trail/trail-notices/"
  thecolab.allowed_domains: "www.heartofbiking.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Nelson Tasman cycle trail sections and notices

Run from the skill folder. Omit `--json` for text.

```bash
python3 scripts/cli.py great-taste --json
python3 scripts/cli.py coppermine --json
```

- **Lead with the trust’s notices.** Include relevant exceptions, dates, closures, warnings and restrictions together. Attribute detours and recommendations to the trust. Do not select a route, infer trail safety or assume open access from an absent notice or a “Complete” road label.
- `meta.notices` contains published text and source anchors. `meta.notice_page` includes the introduction and latest recognised “Updated” date (Pacific/Auckland). Individual notices can be undated or historical. Images, linked documents and interactive maps are unread. Live conditions are unknown.
- If both pages lack notices and the notice panel is blank, `meta.partial` is true. Lead with the warning that notices are unverified. The notice count is unknown. Conflicting headings or an unreadable page give an error.
- Full trail names also work, including `"Tasman’s Great Taste Trail"`. Report `meta.skipped_count` and `meta.skipped` for unreadable cards or notices. A missing warning cannot establish access.
- `meta.overview_notes` includes recognised trust paragraphs about dogs, overall distances and riding time. Preserve start points and scope. Check the notice introduction too. Missing notes leave details unknown.
- `results` contains readable undated section cards. Preserve kilometres, approximate riding time ranges excluding stops, grade labels and their scope. Never sum the cards to infer a route total. Give both source URLs and UTC retrieval times.
- See the [Great Taste Trail](https://www.heartofbiking.org.nz/tasmans-great-taste-trail/) and [notices](https://www.heartofbiking.org.nz/tasmans-great-taste-trail/trail-notices/), or [Coppermine Trail](https://www.heartofbiking.org.nz/coppermine-trail/) and [notices](https://www.heartofbiking.org.nz/coppermine-trail/trail-notices/).

© Nelson Tasman Cycle Trail Trust. The [site footer](https://www.heartofbiking.org.nz/) reserves all rights. No open licence or commercial reuse grant found. Check permission before redistribution. See [source notes](references/source-notes.md).

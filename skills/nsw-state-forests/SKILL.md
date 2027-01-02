---
name: nsw-state-forests
description: "Find New South Wales, Australia State forests by recreation area or highlighted facilities such as toilets, caravan sites and walking tracks. Excludes real-time closures, bookings and site-level guarantees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Forestry Corporation of NSW"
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
  thecolab.source_url: "https://www.forestrycorporation.com.au/visit/forests"
  thecolab.allowed_domains: "www.forestrycorporation.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW State forests

Run from the skill folder. Search forest names and the Includes line with
a case-insensitive substring. Repeat the facility option to require every
specified icon at the forest level. Use icon labels or common variants
such as "walking tracks", "caravan sites", "toilet" and "camping".

```bash
python3 scripts/cli.py --place "Paling Yards"
python3 scripts/cli.py --place Wingello --facility "Camping and picnics" --facility "2WD access" --json
```

- Report all matching forests, the directory count, highlighted labels,
  recreation area wording and forest links. With no filters the single
  page covers forests with dedicated recreation areas only.
- Report any `meta.skipped_count` and names in `meta.skipped` as gaps.
  The directory's `meta.full_list_url`, when present, links to the broader
  list of State forests. The search covers only the recreation directory.
- An icon may apply to just one part of a forest. Keep “Camping and picnics”
  intact. A match does not establish permission to camp, hunt or light a
  fire. No highlight or no match leaves the facility unknown. A null
  Includes line means the source left it blank.
- Report UTC retrieval time. The directory is undated. It gives no live
  access, availability, closure or road condition information.
  Some cloud requests receive HTTP 403. Use a home connection if blocked.

[Directory](https://www.forestrycorporation.com.au/visit/forests) from
Forestry Corporation of NSW. Preserve the credit on every use.
© State of New South Wales through Forestry Corporation.
[Copyright conditions](https://www.forestrycorporation.com.au/about/copyright)
require permission to modify, publish to another website, charge above
cost, include in advertising or a product for sale, or use the logo.
Third-party material and specific notices have separate terms.

See [source notes](references/source-notes.md).

Forestry Corporation’s robots.txt permits general access and excludes the ISYS spider.

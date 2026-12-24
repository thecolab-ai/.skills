---
name: melbourne-community-grocer
description: "Find The Community Grocer’s Melbourne, Australia produce markets by suburb or weekday, with venue access details, weekly times and page announcements. No stock, prices or confirmed dates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "food"
  thecolab.source_owner: "The Community Grocer"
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
  thecolab.source_url: "https://www.thecommunitygrocer.com.au/markets"
  thecolab.allowed_domains: "www.thecommunitygrocer.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# The Community Grocer markets

Read the [Melbourne weekly schedule](https://www.thecommunitygrocer.com.au/markets). Run from this directory.

```sh
python3 scripts/cli.py --day Tuesday --json
python3 scripts/cli.py Flemington
```

Search a suburb, street or venue fragment, ignoring case. Combine with a full weekday name or omit both filters for all listings. Counts refer to regular market cards on this one page.

**Include the page announcement first**, especially closure notices. Keep dates as printed. A notice without years cannot confirm an exact reopening date. A missing announcement leaves exceptions unknown. The regular schedule has no publication date or effective period. Give the source link and UTC retrieval time.

Hours are Melbourne local time (AEST/AEDT). Include access details such as an entrance, room or landmark. The `country` field carries the organiser’s acknowledgement of Traditional Owners. No prices, stock, trading guarantees or next-open predictions.

No match and invalid input exit 2, blocked access 4, network failures 5 and changed layout 6.

Community Pop-Up Markets Ltd. No reuse terms or open licence found on the [market page](https://www.thecommunitygrocer.com.au/markets). Commercial reuse rights unknown. Attribute the organiser and link to the schedule. See [source notes](references/source-notes.md).

The site’s robots.txt restricts search and API paths outside this lookup.

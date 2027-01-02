---
name: whangarei-freedom-camping
description: "Search Whangārei District Council’s New Zealand freedom camping tables and no-camping lists by place. Return site plan links, space wording, seasonal limits and maximum stays for tents and vehicle types. No permission decisions, boundary checks or live availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.place: "whangarei"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Whangārei District Council"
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
  thecolab.source_url: "https://www.wdc.govt.nz/Community/Facilities/Parks-and-recreation/Freedom-camping"
  thecolab.allowed_domains: "www.wdc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Whangārei freedom camping lists

For personal, informational and non-commercial use only. Run from this
folder to read the [council guide](https://www.wdc.govt.nz/Community/Facilities/Parks-and-recreation/Freedom-camping).

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --place "Ocean Beach" --json
python3 scripts/cli.py --place Onerahi --json
python3 scripts/cli.py --place Hatea --json
```

- Search part of a printed location, ignoring case, macrons, punctuation and spaces. Give all
  matching vehicle, tent and no-camping entries together. Preserve qualifiers
  such as overflow, east or west. Different areas can share a site plan.
  Link the PDF for each entry. The lookup does not read the PDF boundaries.
- Keep the exact section and space wording. This column can contain a
  seasonal restriction instead of capacity. Maximum stays are in nights.
  Blank cells are unknown. Both columns are inapplicable to no-camping
  entries. Never fill gaps from another row or the general rule.
- Quote relevant scope and self-contained notes, the [bylaw link](https://www.wdc.govt.nz/Council/Council-documents/Bylaws/Camping-in-Public-Places-Bylaw)
  and source URL. No page revision date is shown. The map's cited bylaw
  year is not a last update. Include UTC retrieval time, matched and total
  entry counts and any skips. Seasonal dates are local to Pacific/Auckland.
- A missing name says nothing about camping permission. No coordinate
  lookup, legal verdict, live spaces or closure checks. Confirm boundaries
  and current conditions with Council, the site plans and posted signs.

The council's [copyright and disclaimer](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright)
limit use, storage and reproduction to personal, informational and
non-commercial purposes. Other copying or republication requires prior
written permission. External materials retain their own copyright.
Credit Whangārei District Council. MIT applies to the code.
See [source notes](references/source-notes.md).

Council robots.txt excludes some links and announcements from crawling and allows the freedom camping guide used here.

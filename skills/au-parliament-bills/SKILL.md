---
name: au-parliament-bills
description: "Find bills currently before the Australian federal Parliament by title or bill ID. Look up introduction dates, originating chambers, parliamentary status, sponsors and portfolios. Excludes passed legislation, votes and state bills."
license: MIT
compatibility: "Requires Python 3.10+, Sydney time zone data and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Parliament of Australia"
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
  thecolab.source_url: "https://www.aph.gov.au/Parliamentary_Business/Bills_Legislation/Bills_before_Parliament?ps=100"
  thecolab.allowed_domains: "www.aph.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bills before Parliament

Run from the repository root. Omit the search for all bills in the listing.

```bash
python3 skills/au-parliament-bills/scripts/cli.py --json
python3 skills/au-parliament-bills/scripts/cli.py --search "aged care"
```

Search matches a title substring or exact bill ID, ignoring case. Report
the title, introduction date, current status and linked bill history.
The originating chamber can differ from the chamber now considering a
bill. A bill's title year can predate its introduction in this Parliament.

Include retrieval time, total, matches and any skipped bills. A missing
match only means absence from the readable current list. It says nothing
about enactment or the law in force. See [source notes](references/source-notes.md).

[Copyright](https://www.aph.gov.au/Help/Disclaimer_Privacy_Copyright#c)
is generally CC BY-NC-ND 4.0, excluding the Commonwealth Coat of Arms
and material otherwise noted. Attribute the author and Parliament of
Australia. The licence only permits non-commercial sharing in unmodified
form. For listed bots, robots.txt disallows automated access to this path;
check that your use is allowed.

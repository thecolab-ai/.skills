---
name: au-ple-computers
description: "Check PLE Computers Australia product prices, model numbers, delivery and Click and Collect labels by branch in WA and Victoria using a PLE code. No reservations, quantity or delivery guarantees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic,wa"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "PLE Computers"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.ple.com.au/"
  thecolab.allowed_domains: "www.ple.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# PLE Computers Australia availability

Take the six digits from a PLE code or from the path after /products/ on
a [PLE listing](https://www.ple.com.au/). Manufacturer part numbers are
separate. One request checks that specific variant at all five branches.

```bash
python3 skills/au-ple-computers/scripts/cli.py PLE-681265
python3 skills/au-ple-computers/scripts/cli.py 689945 --json
python3 skills/au-ple-computers/scripts/cli.py 658293
```

Include the PLE code, model, displayed AUD price, delivery summary and
Click & Collect labels. Keep wait estimates verbatim. An approximate wait
does not confirm branch stock. No postcode, store selection, user account
or checkout is involved. No guarantees about condition, stock, price,
promotional validity or delivery. Excludes product search and quantities.

JSON meta has the source URL, product link, retrieval time in UTC, price,
delivery, collection summary and branch total. No source timestamp is
published for price or stock. Each result lists one branch. No paging.
Exit 2 covers invalid or missing codes, 4 blocked or limited access,
5 network failure and 6 changed, incomplete or inconsistent pages.

[PLE trading terms](https://www.ple.com.au/TermsConditions) say prices are
set at purchase and can change without notice. PLE reserves the right to
decline pricing errors. © PLE Computers Pty Ltd, all rights reserved. No
open licence stated. See [source notes](references/source-notes.md).

---
name: au-ikea
description: "Check IKEA Australia full-size store addresses, local trading hours, restaurant, Småland and Click and Collect schedules, plus listed closures and exceptional dates. Personal non-commercial use only. No stock, collection points or live opening verdict."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "IKEA Australia"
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
  thecolab.source_url: "https://www.ikea.com/au/en/stores/"
  thecolab.allowed_domains: "www.ikea.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# IKEA Australia store hours

Use one full-size store name from the [Australian directory](https://www.ikea.com/au/en/stores/).
Supported names are adelaide, canberra, logan, marsden-park, north-lakes, perth,
rhodes, richmond, springvale and tempe. Quoted spaces also work.

```sh
python3 skills/au-ikea/scripts/cli.py tempe --json
python3 skills/au-ikea/scripts/cli.py logan
python3 skills/au-ikea/scripts/cli.py perth --json
```

Return the address and each section of the Opening hours panel with its
day groups, times and notes. Preserve the difference between Store, Restaurant,
Click and Collect and other departments. Include Closed and Exceptional hours
when listed, retaining dates as DD/MM/YYYY. Times follow the store's IANA zone,
including daylight saving where applicable. Keep past dates attached to their
rows. Never infer today's opening, department exceptions, availability or the
absence of closures. Excludes planning studios and collection points.

JSON has one result per section with label/detail entries. Meta includes the
source, UTC retrieval time, timezone and total sections. The page has no
schedule revision date, so latest_data is null. A Show more control means
paging_complete is false. Report that only rows embedded in the panel were read.

Exit 2 means invalid input, 4 blocked or rate limited, 5 network failure and
6 invalid page. Some cloud requests are refused. Try a home connection.

[IKEA Australia terms](https://www.ikea.com/au/en/customer-service/terms-conditions/)
under Use of IKEA website limit use to personal, non-commercial purposes.
© Inter IKEA Systems B.V. Other uses, including reproduction, distribution
and republication, require prior written consent. The code licence covers code only.
See `references/source-notes.md` for parser and fixture limits.

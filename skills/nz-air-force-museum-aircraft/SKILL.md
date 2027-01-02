---
name: nz-air-force-museum-aircraft
description: "Search aircraft at the Air Force Museum of New Zealand in Wigram, Christchurch. Read the museum’s published serial numbers, specifications and display notes for a chosen aircraft. No live display guarantee or civil register."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Air Force Museum of New Zealand"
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
  thecolab.source_url: "https://airforcemuseum.co.nz/aircraft/"
  thecolab.allowed_domains: "airforcemuseum.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Air Force Museum of New Zealand aircraft

Run from the skill folder with Python 3.10+ and network access. The site
refuses some cloud servers. Use a home connection if blocked.

```bash
python3 scripts/cli.py search Iroquois
python3 scripts/cli.py show bell-uh-1h-iroquois-nz3801 --json
python3 scripts/cli.py show sopwith-pup
```

Search the [aircraft index](https://airforcemuseum.co.nz/aircraft/) by
title or URL slug fragment, ignoring punctuation, case, spaces and accents.
If neither matches and the query contains at least three letters or digits,
search also checks the index descriptions. Treat results marked
`matched_in: card description` as mentions only. They can refer to a
different aircraft. Use `show` to check the specifications.
Omit the search text for all profile links. The total counts index cards
before filtering. If partial, report skipped card positions and count.
An index without readable aircraft cards exits 6. No match exits 2 on a populated complete list or 6 if cards were skipped. Serial numbers are only sometimes in the title or slug.

Pass one exact slug from the results to `show`. Preserve the labels and
order in `specification_lines`. Distinguish replicas, display identities,
military serials and manufacturer numbers. No identification by URL alone.
A missing location is unknown. A display note describes the profile,
without guaranteeing current public access.

Cite the museum, page URL, page modification time and UTC retrieval time.
The index and individual profiles have separate modification times. An
index timestamp can predate entries on that page. Inventory and display
update dates are unknown.

The [museum terms](https://airforcemuseum.co.nz/terms/) require permission
from the museum or relevant rights holder to reproduce material unless
otherwise stated. No open licence identified. Link to the profile.
[Robots instructions](https://airforcemuseum.co.nz/robots.txt) permit general
access, restrict some crawlers and reserve training rights. Check your use
is permitted. No images or historical narratives returned.

See [source notes](references/source-notes.md). `scripts/provenance.py`
supplies metadata. `scripts/test_contract.py` runs offline and
`scripts/smoke_test.py` checks the live index.

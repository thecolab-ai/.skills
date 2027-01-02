---
name: hamilton-playgrounds
description: "Find Hamilton, New Zealand playgrounds by suburb, equipment and facilities such as flying foxes, swings, water play and disability-friendly equipment. Returns council matches, suburbs and links. No current opening or safety checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.place: "hamilton"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Hamilton City Council"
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
  thecolab.source_url: "https://hamilton.govt.nz/community-spaces/playgrounds"
  thecolab.allowed_domains: "hamilton.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hamilton playgrounds

Search [Hamilton City Council's playground directory](https://hamilton.govt.nz/community-spaces/playgrounds)
by one facility, one suburb or both. Use a numeric ID or exact directory
label. Names ignore case, macrons, quotes and dash styles. Check the
returned labels before quoting any result.
The examples use the IDs for disability-friendly equipment and swings at verification.

```bash
python3 skills/hamilton-playgrounds/scripts/cli.py --facilities --json
python3 skills/hamilton-playgrounds/scripts/cli.py --suburbs --json
python3 skills/hamilton-playgrounds/scripts/cli.py --facility Swings --suburb Pukete --json
python3 skills/hamilton-playgrounds/scripts/cli.py --facility 184 --json
python3 skills/hamilton-playgrounds/scripts/cli.py --facility 217 --page 2 --json
```

- Leave at least five seconds between calls. Name lookups read the index first
  and wait five seconds internally. IDs take one request.
  The list of filters includes amenities of the surrounding parks.
  A match describes a council directory tag. It cannot confirm current
  access, condition, closures or suitability for a particular visitor.
- Give the filter, name, suburb, park link, council source URL and UTC
  retrieval time. No listing update date is shown. Do not equate
  disability-friendly equipment with accessible toilets or a fully accessible park.
- `total` counts available filters or the council's matching playgrounds.
  When `partial` is true, report `skipped_count` and the names in `skipped`.
  Include the directory description when relevant and present.
  Results are one page at a time. Follow `next_page` until `paging_complete`
  is true. Only `all_results_returned` means this response alone covers
  all matches. Order may change between calls. Check for duplicate links
  and reconcile counts before presenting a combined list.
- Exit 2 means invalid input, 4 blocked or rate limited, 5 service failure
  and 6 unverified results, including missing ranges and pages beyond the end.

© Hamilton City Council. Under its [terms](https://hamilton.govt.nz/terms-of-use),
use only for personal, informational and non-commercial purposes with source
and copyright acknowledged. Other use requires permission.
See [source notes](references/source-notes.md).

Hamilton’s robots.txt asks for five seconds between requests, blocks Bytespider and permits search and AI input but excludes training.

A verified zero for the selected filters exits 0 on page one. A page beyond an empty listing exits 2.

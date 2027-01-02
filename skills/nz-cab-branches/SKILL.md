---
name: nz-cab-branches
description: "Look up Citizens Advice Bureau branches and satellite clinics in New Zealand by name, town or hours notice. Includes physical and mailing addresses, phone numbers, opening hours, holiday notices and closed listings. No open-now checks or client advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Citizens Advice Bureaux New Zealand"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.cab.org.nz/assets/data/locations.json"
  thecolab.allowed_domains: "www.cab.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Citizens Advice Bureau branch listings

Search the [NZ branch directory](https://www.cab.org.nz/find-a-cab/cab-locations) for phone numbers, addresses and the published opening hours text.

```bash
python3 scripts/cli.py --search 'Christchurch City'
python3 scripts/cli.py --search Hāwera --json
python3 scripts/cli.py --search Amberley --json
python3 scripts/cli.py --page 2 --json
```

Search uses part of a name, physical address or hours notice, ignoring case, accents, quotes and dash styles. Check `matched_fields`. A notice may mention a satellite service or another office in a different town. Keep `mailing_address` separate from the physical `address`.

Omit the search for all listings. Results follow directory order, ten per page. Follow `meta.next_page` until null. Each command downloads a fresh list. `listed` counts downloaded records and `total` counts verified matches. If `meta.skipped_count` is positive, report partial coverage and name the omitted entries from `meta.skipped`. Paging covers that snapshot only. CAB publishes no separate count in this file.

**Read the entire address and hours notice together.** Some entries describe permanent closure, holiday exceptions, satellite clinics or appointment requirements. Keep those conditions with the hours. Times are local to the NZ branch. Preserve missing years and ambiguous dates as written. A missing phone is unknown. A listing does not establish current operation or walk-in availability. Information may be outdated. Check the linked branch before travelling.

JSON includes the directory URL, retrieval time in UTC, each entry's edit time with offset and the latest edit among returned rows. Edit times give no guarantee of current hours. Exit 2 means invalid input or no match on that page, 4 blocked or limited, 5 network failure, 6 unusable directory. See [source notes](references/source-notes.md).

© Citizens Advice Bureaux New Zealand Incorporated. Under the [copyright conditions](https://www.cab.org.nz/terms-and-conditions/copyright), CABNZ permits accurate, non-misleading reproduction for personal or non-commercial use. Acknowledge the source and copyright when sharing. Other reproduction requires written permission unless allowed by law. Third-party material is excluded. See the [terms](https://www.cab.org.nz/terms-and-conditions). No affiliation or endorsement is implied.

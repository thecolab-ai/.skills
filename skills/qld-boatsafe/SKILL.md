---
name: qld-boatsafe
description: "Look up approved BoatSafe training providers for boat and jet ski licences in Queensland, Australia by area serviced, listed suburb, postcode, provider or boat and personal watercraft (PWC) flags. No prices, bookings or licence decisions."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "transport"
  thecolab.source_owner: "Queensland Department of Transport and Main Roads"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.data.qld.gov.au/dataset/boatsafe-training-organisations"
  thecolab.allowed_domains: "www.data.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland BoatSafe training providers

Use Python 3.10+ and internet access from this directory.

```bash
python3 scripts/cli.py --area Gladstone
python3 scripts/cli.py --area Cairns --course pwc --json
python3 scripts/cli.py --provider Cardwell --suburb Dungeness --postcode 4850 --course boat
```

- Omit filters for the full [TMR register](https://www.data.qld.gov.au/dataset/boatsafe-training-organisations).
  Combine case-insensitive fragments of the provider title and service area
  with the exact listed suburb or four-digit postcode. A service area can
  span multiple places. No radius or nearest-provider search.
- `--course boat` and `--course pwc` require a published Yes for Boat or
  personal watercraft respectively. Keep both flags in the answer. A null
  means unknown. A website is optional. Links are supplied by the register
  and have not been checked.
- Cite Queensland Department of Transport and Main Roads, source URL,
  file modification date and UTC retrieval. State returned and total
  listings, skipped rows, unknown fields and warnings. Multiple training
  locations can share the same visible fields. Keep source row numbers.
- The [public finder](https://www.qld.gov.au/transport/boating/licences/boatsafe)
  has more contact details. Registration changes, fees, dates, eligibility
  and course availability are outside this lookup.

Queensland Department of Transport and Main Roads publishes this dataset
under [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
Credit TMR and note filtering, omitted contact fields and extracted links.
[robots.txt](https://www.data.qld.gov.au/robots.txt) disallows automated
access to the API path. Check that your use is allowed.
See [source notes](references/source-notes.md).

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.

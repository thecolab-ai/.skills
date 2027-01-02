---
name: nsw-ses-units
description: "New South Wales, Australia State Emergency Service (NSW SES) volunteer unit directory. Find published unit addresses by zone, unit name, address locality or postcode. Includes postal addresses. No dispatch, catchments, opening hours or current warnings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "NSW State Emergency Service"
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
  thecolab.source_url: "https://www.ses.nsw.gov.au/zones-and-units"
  thecolab.allowed_domains: "www.ses.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW SES unit directory

Find published addresses for NSW State Emergency Service units in
[Zones and units](https://www.ses.nsw.gov.au/zones-and-units). Run from this skill folder.

```bash
python3 scripts/cli.py --zone "South Eastern Zone" --postcode 2536
python3 scripts/cli.py --name Albury --json
```

- Supply a zone, part of a unit name, an exact address locality
  (`--locality`) or a four-digit postcode. Filters combine. Name
  and locality ignore case, accents, quotes and dash styles.
  Postcodes and localities match addresses,
  which can differ from unit names and areas served.
- Prefer one zone when known. Choices are `metro`, `north-eastern`,
  `north-western`, `northern`, `south-eastern`, `southern` and `western`.
  The displayed zone names also work, with or without the word Zone.
  Otherwise a lookup reads all seven pages in sequence. Report matches
  against readable listings on the pages checked. Report any skipped items
  from `meta.skipped_count` and `meta.skipped`. A missing page fails the search.
- The Local SES Units grid includes offices and headquarters. Use
  `listing_type` to distinguish `unit`, `office`, `headquarters` and `other`
  before counting units. The separate zone headquarters panel is excluded.
  `facebook_url` is the optional link on the card. It is never opened.
- Keep the unit, both address lines when present, locality, state,
  postcode, zone, credit, source link and UTC retrieval time together.
  The listings are undated. Coverage and currency are unknown. Some are
  postal addresses. Never infer walk-in access, emergency dispatch,
  service boundaries, opening hours or evacuation sites.
  See [source notes](references/source-notes.md).

© State of New South Wales (NSW State Emergency Service) 2023.
The [copyright notice and disclaimer](https://www.ses.nsw.gov.au/privacy-copyright-disclaimer)
state CC BY 4.0 with exceptions and also limit display and copying to
unaltered material. Retain all notices. Retransmission, distribution and
commercial use require NSW SES permission. Follow the
[terms of use](https://www.ses.nsw.gov.au/about-us/terms-of-use)
and any third-party terms on linked resources.

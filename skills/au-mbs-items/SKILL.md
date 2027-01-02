---
name: au-mbs-items
description: "Look up Australia's Medicare Benefits Schedule (MBS) by item number for personal reference. Returns the description, group, linked note IDs, fixed schedule fee, published benefit amounts and update dates. Excludes derived fees, eligibility checks, claims and gap estimates."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Department of Health, Disability and Ageing"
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
  thecolab.source_url: "https://www9.health.gov.au/mbs/fullDisplay.cfm?q=23"
  thecolab.allowed_domains: "www9.health.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Medicare Benefits Schedule item lookup

Read one fixed-fee item from [MBS Online](https://www9.health.gov.au/mbs/) for personal reference. No credentials. No interpretation of clinical indications, billing rules, patient eligibility, actual charges, out-of-pocket costs or claims.

## Usage

Run with Python 3.10+ and the Australia/Sydney time zone database from the skill folder.

```sh
python3 scripts/cli.py 23
python3 scripts/cli.py 104 --json
python3 scripts/cli.py "MBS item 10960" --json
```

Supply one exact item number without leading zeros. A quoted label such as "Item #23" or "MBS–item 23" is also accepted. Preserve each benefit percentage with the published amount in Australian dollars. Do not select a rate for a person. Keep any Extended Medicare Safety Net cap separate. A missing cap is unknown. Derived fees are unsupported.

A listed item returns one result with the description, category, dates, fee, benefit lines and cap. Include the group, subgroup and subheading where shown. Cite the item URL. `note_ids` lists the explanatory notes linked from that item. Note text, legend interpretation and other items are outside this lookup.

If `meta.partial` is true, report `skipped_count` and the names in `skipped`. Unreadable or repeated benefit rates are withheld. A fixed fee and at least one verifiable rate are required.

The item start, descriptor update and schedule fee update are separate calendar dates. Metadata includes their latest date, the source URL and UTC retrieval time. The page has no guaranteed current-as-of date. Invalid input exits 2, access restriction 4, fetch failure 5, unverifiable item 6. See [source notes](references/source-notes.md).

## Rights

© Commonwealth of Australia. [MBS copyright](https://www.mbsonline.gov.au/internet/mbsonline/publishing.nsf/Content/copyright) allows a single unaltered copy or part for personal non-commercial use and recognises statutory fair dealing. Acknowledge the Commonwealth and retain the original copyright and [disclaimer](https://www.mbsonline.gov.au/internet/mbsonline/publishing.nsf/Content/disclaimer) notices with any permitted reproduction. Retransmission, distribution or commercialisation requires prior written approval. Link to the official page when sharing.

A verified empty lookup exits 0. The source and retrieval time remain available even when no records are listed.

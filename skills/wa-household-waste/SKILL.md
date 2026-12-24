---
name: wa-household-waste
description: "Look up Western Australia household hazardous waste (HHW) drop-off locations. Find WALGA permanent facilities, contact numbers, managers, opening hours and holiday closures by place. Personal use in Australia. No material-specific acceptance, temporary days or live open status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "environment"
  thecolab.source_owner: "Western Australian Local Government Association"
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
  thecolab.source_url: "https://walga.asn.au/policy-and-advocacy/our-policy-areas/waste/programs/household-hazardous-waste-%28hhw%29"
  thecolab.allowed_domains: "walga.asn.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Western Australia household hazardous waste facilities

Read WALGA's [permanent facility tables](https://walga.asn.au/policy-and-advocacy/our-policy-areas/waste/programs/household-hazardous-waste-%28hhw%29) for personal, non-commercial use. This site refused connections outside Australia during verification. Run from an Australian connection in this skill directory.

```sh
python3 scripts/cli.py --search Fremantle --json
python3 scripts/cli.py --area regional --search Bunbury
python3 scripts/cli.py --search "Red Hill" --json
```

- Search matches a case-insensitive phrase in a facility name, location or manager. Omit the search for all entries. `--area metro` selects Metropolitan Facilities and `--area regional` selects Non Metropolitan Facilities.
- Show the full printed hours, holiday exceptions, facility, manager, address and contact together, retaining the original wording. Times are local to Western Australia (AWST, UTC+8). The page has no schedule date. Report the UTC retrieval time and leave current opening unknown.
- This covers permanent household hazardous waste (HHW) facilities. Temporary collection days, commercial waste and item eligibility are outside scope. Link the WALGA page for the full program limits and exclusions. Do not infer acceptance at an individual site.
- `total` is the published directory size and `returned` counts matches. No match exits 2. Blocked requests exit 4, connection failures 5 and incomplete tables 6.

[WALGA intellectual property terms](https://walga.asn.au/intellectual-property) reserve all rights and permit personal non-commercial reproduction in original form without alteration. Other use requires written consent unless permitted by law. See the [disclaimer](https://walga.asn.au/disclaimer) and [source notes](references/source-notes.md).

WALGA’s robots.txt allows all paths.

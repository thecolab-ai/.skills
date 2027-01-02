---
name: act-park-and-ride
description: "Find Park and Ride car parks in Canberra, ACT, Australia by district, name or access street and check which entries carry a permit-required label. No live spaces, fees, permit decisions or applications."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.place: "canberra"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport Canberra, ACT Government"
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
  thecolab.source_url: "https://www.transport.act.gov.au/travel-options/bus/park-and-ride"
  thecolab.allowed_domains: "www.transport.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canberra Park and Ride

Use Python 3.10+ with time zone data and the repository library. Run from
this folder. Space requests at least 20 seconds apart per robots.txt.
The site can refuse cloud connections. Try a home connection if blocked.
Stop on rate limits.

```bash
python3 scripts/cli.py --search Mawson --json
python3 scripts/cli.py --marking required
```

With no filters, read all district lists on the [Transport Canberra
page](https://www.transport.act.gov.au/travel-options/bus/park-and-ride).
Search matches part of a district, site or access description, ignoring case.
Combine with `--marking required`, `mixed` or `unmarked` to narrow by label.

Report district, site, access and exact label. Mixed means the listing
mentions both permit and non-permit spaces. A missing label means unknown
conditions. Parking is first come, first served. Never infer availability,
current signage, fees or permit eligibility. Include matched and listed
totals, source, UTC retrieval time and page date (`latest_data`, Canberra
local calendar, AEST/AEDT). The rules' effective date is unknown. Flag
pages over a year old and leave current conditions unconfirmed.

A search that matches nothing in the published list exits 2. A page that
states 0 locations exits 6, as nothing else on it confirms that. Neither says
anything about parking permission.

[ACT Government copyright](https://www.transport.act.gov.au/copyright-and-disclaimer)
allows personal use and non-commercial use within an organisation.
Other reproduction, adaptation, publication, distribution or commercialisation
requires permission. See [source notes](references/source-notes.md).

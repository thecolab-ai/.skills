---
name: nz-health-shuttles
description: "Find Hato Hone St John Waka Ora Health Shuttle locations and regional phone contacts for transport to health appointments in New Zealand. Includes booking line hours, koha, repeat trips and general accessibility information. No routes, trip availability, bookings or emergency dispatch."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Hato Hone St John"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://www.stjohn.org.nz/what-we-do/community-programmes/health-shuttles-stjohn/"
  thecolab.allowed_domains: "www.stjohn.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Waka Ora Health Shuttle contacts

Use the [Hato Hone St John directory](https://www.stjohn.org.nz/what-we-do/community-programmes/health-shuttles-stjohn/)
for non-emergency transport enquiries. From the skill folder, list all
locations or filter by part of a location and/or regional heading.
Filters ignore case, punctuation, spaces and macrons.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --location Whangamata --json
python3 scripts/cli.py --region "South Island" --location Southland
```

Return the listed location and region with their published freephone number.
Keep the general number separate. Hours are for phone enquiries, including
the public holiday exception, in assumed NZ local time (Pacific/Auckland).
Do not infer operating times, pickups or geographic coverage. The service
describes more communities than there are location labels in its table.

Use `meta.service_notes` for published general information about return
trips, wheelchair access, usual service days, repeat bookings and funding.
Only some vehicles have accessibility features. Keep these notes separate
from phone hours. Missing details and availability for a particular ride
are unknown.

Report partial results and unknown numbers. Cite the source URL and UTC
retrieval time. The table gives no update date. No calls, bookings or
emergency dispatch.

[© Hato Hone St John, all rights reserved](https://www.stjohn.org.nz/what-we-do/community-programmes/health-shuttles-stjohn/).
No general or commercial reuse grant was identified. Check permission for
reuse. See [source notes](references/source-notes.md).

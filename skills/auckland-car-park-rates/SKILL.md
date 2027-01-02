---
name: auckland-car-park-rates
description: "Look up central Auckland casual parking fees, hours, public holiday exceptions and vehicle entrances in New Zealand. Covers Civic, Victoria Street, Fanshawe Street and Upper Queen Street car parks. No live spaces, cost calculations or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "transport"
  thecolab.source_owner: "Auckland Transport"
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
  thecolab.source_url: "https://at.govt.nz/driving-and-parking/find-parking/parking-in-central-auckland"
  thecolab.allowed_domains: "at.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Central Auckland car park fees

Run from the skill folder using Python 3.10+ and network access. Each
command reads one of the four [central car park pages](https://at.govt.nz/driving-and-parking/find-parking/parking-in-central-auckland).

```bash
python3 scripts/cli.py civic
python3 scripts/cli.py victoria --json
python3 scripts/cli.py fanshawe --json
python3 scripts/cli.py upper-queen
```

- Report the casual rate bands in NZD with their exact day and time
  ranges. Use Auckland local time including daylight saving.
- Include rate notes, holiday closures, access limits and vehicle entry
  information. A public holiday price does not establish that the car park
  opens that day. A missing holiday rule means unknown.
- These pages give no clear rate update date or effective period. Use
  the UTC retrieval time and identify the schedule as undated. The
  posted price at entry can differ.
- No duration calculations, vacancy estimates, bookings, leased spaces,
  mobility concessions or special vehicle rates. An error means unknown.
- The pages say Auckland Council now manages this information. Auckland
  Transport hosts it during the transition. A page move or changed
  schedule layout may require a parser update.

## Reuse

[Auckland Transport platform terms](https://at.govt.nz/about-us/about-this-site/terms-conditions/website-mobile-app-digital-terms-of-use)
limit viewing availability to personal and domestic purposes. The
[AT copyright statement](https://at.govt.nz/about-us/about-this-site/terms-conditions/copyright-statement)
covers personal, non-commercial access and single-copy downloads.
Reproduction requires accuracy, acknowledgement of the source and
copyright, and a context that is neither misleading nor derogatory.
Credit © Auckland Transport. Marks require permission. See
[source notes](references/source-notes.md).

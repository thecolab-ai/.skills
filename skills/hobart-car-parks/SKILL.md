---
name: hobart-car-parks
description: "Look up council multi-storey car park hours, entrances, accessible parking, EV charging details, height limits and car or motorcycle parking fees in Hobart, Tasmania, Australia. Covers Argyle Street, Centrepoint and Hobart Central, including Sunday rates and holiday exceptions. No live spaces or cost calculation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.place: "hobart"
  thecolab.category: "transport"
  thecolab.source_owner: "City of Hobart"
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
  thecolab.source_url: "https://www.hobartcity.com.au/Services/Parking-and-transport/Parking/Car-parks"
  thecolab.allowed_domains: "www.hobartcity.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hobart multi-storey car parks

Read the City of Hobart's [car park directory](https://www.hobartcity.com.au/Services/Parking-and-transport/Parking/Car-parks) detail page for one council multi-storey facility. Choose `argyle` for Argyle Street, `central` for Hobart Central or `centrepoint` for Centrepoint. Quoted full names and “Argyle St” also work.

```sh
python3 skills/hobart-car-parks/scripts/cli.py central
python3 skills/hobart-car-parks/scripts/cli.py "Hobart Central Car Park" --json
python3 skills/hobart-car-parks/scripts/cli.py argyle --json
```

Each result gives the address, height limit in metres, regular local hours (Australia/Hobart, AEST or AEDT) and AUD fees. Standard duration bands distinguish cars and motorcycles. Overnight charges and the Sunday/public holiday schedule are separate.

Where published, report vehicle and pedestrian entry, skybridge, total parking bays, accessible parking conditions, EV charging notes and after-hours release details. Keep outage notices with the charging information. Capacity is a count of bays, never a vacancy count.

If `meta.partial` is true, identify `skipped_count` and the days or duration bands in `skipped`. Omitted entries are unknown.

A holiday rate does not establish that the facility opens. Keep `public_holiday_opening` with the rates. A null means unknown. The source gives no effective date. `--json` includes the source URL and UTC retrieval time in `meta`. These pages cannot confirm current access or vacancy. The lookup excludes concessions, payment app fees, release fees, street parking and parking cost calculations.

[Council's website disclaimer](https://www.hobartcity.com.au/Council/About-Council/Governance-and-transparency/Website-disclaimer) allows personal use only. Direct reproduction in another form, application, document or website requires express written consent. Accuracy and continued validity are not guaranteed. See [source notes](references/source-notes.md).

Hobart robots.txt excludes parking accordion pages but allows the individual car park pages used here.

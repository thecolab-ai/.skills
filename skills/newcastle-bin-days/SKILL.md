---
name: newcastle-bin-days
description: "Find a Newcastle NSW, Australia household bin collection weekday, week number and calendar link for a street address or map point. Includes published holiday notices. No next-date calculation or service guarantee."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "newcastle"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "City of Newcastle"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://services-ap1.arcgis.com/CNeUPE1voVc22gNk/arcgis/rest/services/WasteCollectionDay_GDA2020/FeatureServer/0"
  thecolab.allowed_domains: "services-ap1.arcgis.com,newcastle.nsw.gov.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Newcastle household bin collection

Run from this directory using Python 3.10+ and network access.

```sh
python3 scripts/cli.py --address '290 King Street Newcastle'
python3 scripts/cli.py --point 151.66 -32.90 --json
```

Give the number, street and suburb. The map uses both short and long street
types. The CLI tries the supplied spelling first, then expands common types
such as St, Rd and Ave if needed. NSW and a four-digit postcode are optional. A supplied
postcode must match the address layer.
The first example locates City Hall. An address goes to Council's public
ArcGIS service. Use only a location the user agrees to share. Alternatively
give a WGS84 point, longitude then latitude in decimal degrees. This
returns the collection label for a point. It does not list addresses.

Report the regular weekday, Council week number, map calendar link,
printable PDF (`printable_calendar_url`) when available and
[holiday notice](https://newcastle.nsw.gov.au/residents-and-community/waste-and-recycling/household-bin-collection).
Dates are Newcastle local time (Australia/Sydney, AEST or AEDT). Check
the year on the calendar and special dates. Do not infer bin colours,
a specific pickup date or service eligibility from the zone. If the
point touches multiple zones, report all matches and the ambiguity.

Include the [Council map](https://experience.arcgis.com/experience/43e7aa07afce4e268fd66793f02ee0e4),
returned and total matches, any missing data, UTC layer edit times and
retrieval time. A missing match leaves service unknown. The holiday
section has no separate update date.

The [City disclaimer](https://newcastle.nsw.gov.au/disclaimer) applies.
No open licence was identified on the map items. Check permission for
reuse. See [source notes](references/source-notes.md).

Newcastle robots.txt excludes search paths, and ArcGIS returned HTTP 403 for robots.txt.

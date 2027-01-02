---
name: nsw-shellfish-status
description: "Read Australian NSW commercial shellfish harvest area status labels, classifications, dated reasons and conditions by estuary, zone or reference. No legal permission, recreational collection or food safety advice."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "NSW Food Authority"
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
  thecolab.source_url: "https://www.foodauthority.nsw.gov.au/industry/shellfish/status"
  thecolab.allowed_domains: "www.foodauthority.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW shellfish harvest area listings

Use the [NSW Food Authority list](https://www.foodauthority.nsw.gov.au/industry/shellfish/status)
for commercial harvest areas. **The Authority warns the list can lag
closures and opening restrictions, is not legally binding and farmers
should confirm status before harvest.** Never infer safety or permission
from a label, a missing match or the absence of a closure.

Run from this directory. Search matches part of a zone or estuary name
ignoring case, or an exact reference. Without a filter it reads all cards.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --search "Hastings River" --json
python3 scripts/cli.py --search "Berrys Bay" --json
```

- Quote the zone, estuary, reference, classification, displayed date and
  all reasons alongside the listed status. An Open label can have
  restrictions. Keep previous reasons separate. Dates on individual
  reasons may differ from the date beside the label.
- Give the source link, list update and UTC retrieval time. Use the
  displayed dates verbatim. Hidden machine timestamps disagree with
  visible times. The source does not label the time zone. Age flags
  assume NSW time (Australia/Sydney including daylight saving).
- Report any partial coverage, skipped areas, old page or old zone dates.
  Filter counts refer to the full page. [Source notes](references/source-notes.md)
  explain the date checks, coverage and errors.

Includes material © State of New South Wales through the NSW Food Authority,
sourced from NSW Food Authority, www.foodauthority.nsw.gov.au.
[Copyright](https://www.foodauthority.nsw.gov.au/node/1016) permits reuse
with the prescribed credit unless otherwise marked. Advertising and
separate use of logos, styles or branding require permission. Third-party
material is excluded. See the [disclaimer](https://www.foodauthority.nsw.gov.au/node/1021).

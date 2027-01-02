---
name: nsw-tolls
description: "Read Sydney, Australia toll prices by road as listed by the NSW Government, including vehicle class wording, toll points and Harbour Bridge and Tunnel time bands. No trip totals, vehicle classification or effective date guarantee."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "sydney"
  thecolab.category: "transport"
  thecolab.source_owner: "State of New South Wales"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.nsw.gov.au/driving-boating-and-transport/driving-nsw/tolling/toll-costs-by-road"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sydney road toll tables

Read the [NSW Government table](https://www.nsw.gov.au/driving-boating-and-transport/driving-nsw/tolling/toll-costs-by-road)
from the skill folder. This is a lookup of the page's published figures.
**Tariff effective dates are unknown.** Prices may be outdated. Include
the page’s Last updated date, retrieval time and any warnings in the answer.

```bash
python3 scripts/cli.py --road "Harbour"
python3 scripts/cli.py --road "North Ryde" --json
python3 scripts/cli.py --road M7 --json
```

- Omit the filter for all sections. The case-insensitive substring matches
  road headings, ignoring spaces, dashes, accents and quotes. If no heading
  matches, it searches M2 toll points and named Cross City and Lane Cove
  tunnel prices. Read the matching point within the full road section.
  Report every matching heading and any skipped roads in the warning.
  A skipped price is unknown. One request reads the
  entire page. JSON returns meta and results.
- Quote the class dimensions specific to each road. Keep each price with
  its class, time band or toll point. The Harbour table covers all vehicles.
  Sydney uses AEST (UTC+10) or AEDT (UTC+11 during daylight saving).
  Retrieval time is UTC. Dollar amounts are AUD including GST.
- Quote multi-part prices without converting units, classifying a vehicle
  or calculating a journey cost. The M7 table mixes dollar signs with
  cents per kilometre. The M4-M8 Link leaves a final amount unlabelled.
  Never infer the missing meaning. Rebates and other fees are outside scope.

© State of New South Wales. For current information go to www.nsw.gov.au.
[CC BY 4.0 with exceptions](https://www.nsw.gov.au/nsw-government/about-website/copyright)
including third-party material, symbols and logos. The CLI extracts
selected tables and normalises spacing. See `references/source-notes.md`.

The NSW Government’s robots.txt excludes /search/ and /search? paths, which this lookup does not use.

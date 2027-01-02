---
name: nsw-breastscreen
description: "Look up BreastScreen NSW mobile van visits and fixed screening clinics by name, address or postcode. Returns published visit notes, hours, accessibility, parking, transport and service notices. No appointments, live opening checks or medical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "health"
  thecolab.source_owner: "Cancer Institute NSW"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.breastscreen.nsw.gov.au/api/search/locations"
  thecolab.allowed_domains: "www.breastscreen.nsw.gov.au,www.cancer.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# BreastScreen NSW screening locations

From this folder, match at least three characters of a listing title,
ignoring case, accents, quotes and dash styles. A town can have several
matches. Use `--address` for address text, or supply a four-digit postcode
to match printed postcodes. This does not find nearby sites. The query stays local.

```bash
python3 scripts/cli.py Dungog
python3 scripts/cli.py Nowra --json
python3 scripts/cli.py 2560 --json
python3 scripts/cli.py "George St" --address --details
```

Cite the [directory](https://www.breastscreen.nsw.gov.au/screening-location/),
location URL and UTC retrieval time. Give the service type, address,
visit and booking notes, service notices, day exceptions and schedule
notes together. Report skipped records and partial coverage. Treat
absent details as unknown. A false wheelchair flag means access is
unconfirmed. For accessibility, transport and parking, request `--details`
with three or fewer matches. Quote the individual page notes together,
including any stairs or alternative locations. A skipped detail page
leaves the directory row available when other pages verify.

Schedules use site local time, generally Australia/Sydney and
Australia/Broken_Hill in Broken Hill. Preserve the printed dates and
times. The directory is undated. Visits can be provisional or past.
Never infer current opening, eligibility or available appointments.

This site refused cloud and home connections outside Australia during
testing. Use an Australian connection. An empty directory exits 6. No local match or invalid input exits 2,
blocked access 4, network failure 5 and unverifiable data 6.

© State of New South Wales (Cancer Institute NSW). For current information
go to www.cancer.nsw.gov.au. No Creative Commons icon was evident for the
directory. Under the [copyright conditions](https://www.cancer.nsw.gov.au/what-we-do/get-in-touch/copyright),
retrieve for personal, clinical, educational or research use only.
Commercial use, reproduction and transmission require permission unless
an explicit exception applies. Include the copyright notice and disclaimer
in any permitted copy. See [source notes](references/source-notes.md).

BreastScreen NSW robots.txt allows the directory and API, while the
separate Cancer Institute copyright site blocks named crawlers including
GPTBot and asks for five seconds between requests.

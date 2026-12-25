---
name: qld-breastscreen
description: "Look up BreastScreen Queensland screening locations in Australia from a public town-centre coordinate. Returns street addresses, mobile van visit dates or approximate next visits and site links. Cannot check eligibility, available appointments or live opening."
license: MIT
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "State of Queensland (Queensland Health)"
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
  thecolab.source_url: "https://www.breastscreen.qld.gov.au/find-a-location"
  thecolab.allowed_domains: "www.breastscreen.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# BreastScreen Queensland location finder

Read [BreastScreen Queensland](https://www.breastscreen.qld.gov.au/find-a-location) listings for a public point such as a town centre. The search sends the coordinates to Queensland Health and includes them in the source URL. Use a public place, never a patient's home or personal details.

## Usage

Run with Python 3.10+ from the skill folder. These examples use a Rockhampton point.

```sh
python3 scripts/cli.py --origin=-23.37862,150.50888
python3 scripts/cli.py --origin=-23.37862,150.50888 --page 2 --json
```

Use the equals sign and latitude,longitude in decimal degrees, up to six decimal places. The CLI checks a broad Queensland bounding rectangle only. No geocoding or appointment requests. The finder orders results and may include distant locations. Never infer distances, eligibility, availability or the nearest available appointment.

## Reading results

Keep street address lines and mobile van wording together. Preserve approximate dates such as “Next due” without estimating a day. Queensland dates use AEST (UTC+10). A missing visit label means no dates shown. The index is undated. Dates may have passed and some linked detail pages can be blank. Check the finder before relying on a listing.

One page per call, up to ten results. JSON metadata gives the total for this origin, page, returned count, next page, source URL and UTC retrieval time. Follow next_page until null. Pages can change between calls. If the finder displays "No results for 'Queensland'" on page 1 for this point, the lookup succeeds with no results and screening availability stays unknown. Zero counts without that notice exit 6. Bad input or an out-of-range page exits 2, access restriction 4, network error 5, unverifiable page 6.

## Attribution and access

© The State of Queensland (Queensland Health). [Copyright statement](https://www.health.qld.gov.au/global/copyright-statement) specifies [CC BY-ND 4.0](https://creativecommons.org/licenses/by-nd/4.0/) unless otherwise indicated. Retain the copyright notice, source attribution and licence. Do not distribute modified copyright material. Third-party exclusions apply.

For later pages with start_rank, robots.txt disallows automated access to this path; check that your use is allowed. See [source notes](references/source-notes.md).

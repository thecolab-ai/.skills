---
name: nz-care-park
description: "Look up New Zealand Care Park locations and their posted drive-up and online parking rates, ticket limits, early bird windows and entry conditions. Covers individual tariff tables and notices, including Wellington Regional Hospital and SkyCity Auckland. No bookings, quotes or vacancy."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Care Park New Zealand"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.carepark.co.nz/find-a-care-park/"
  thecolab.allowed_domains: "www.carepark.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Care Park New Zealand

Run from the skill folder with Python 3.10+ and internet access.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --search "Te Aro" --json
python3 scripts/cli.py wellington-regional-hospital
python3 scripts/cli.py centreport-wellington --json
python3 scripts/cli.py skycity-car-park --json
```

Omit the park to list the [Care Park finder](https://www.carepark.co.nz/find-a-care-park/).
Use `--search` for local name or address matching, ignoring case,
accents, quotes and dash styles. The total covers the full finder.
Use an exact `park` slug from the results to fetch that location. An unknown
slug exits 2. Totals count park listings or all published rate sections
on the selected page, including sections without tables. For monthly
parking by enquiry only, keep the contact instructions and report the
price as unknown (`bands` is empty).

Give the location, opening text and relevant entry, payment and reset
conditions from `meta.more_information` alongside the rate. Keep each
day in `meta.weekly_hours` separate from any standalone time in the
opening text. Report discrepancies and any `skipped_count` and `skipped`
entries. A partial tariff table can omit bands. Keep each
section title and its full conditions with the time bands and both NZD
price columns. Times are local (Pacific/Auckland). Some fees appear only
in prose. Report absent bands, nulls and dashes as unknown prices. Only
an explicit free period is free. Do not fill gaps or resolve contradictions.
Different car parks or restricted groups may appear on the same page.

Include the page URL, page edit and UTC retrieval time. Edits can be old
and do not date the prices. No current price guarantee, vacancy, booking
or calculated totals. [Care Park’s terms](https://www.carepark.co.nz/about-us/terms-and-conditions/)
say the contract on signs at each location applies. © Care Park, all
rights reserved. No open licence identified. For GPTBot and certain other
named crawlers, robots.txt disallows automated access to this path; check that your use is allowed.
See [source notes](references/source-notes.md).

An empty finder, rate panel or header-only table exits 6. A monthly enquiry section can have no bands.

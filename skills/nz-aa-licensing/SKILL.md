---
name: nz-aa-licensing
description: "Look up AA driver licensing agents, centres and mobile units in New Zealand by town or region. Returns addresses, published hours, mobile visit dates as listed and service notes including overseas conversion cutoffs. No bookings, open-now check or eligibility advice. Personal non-commercial use only."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "New Zealand Automobile Association"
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
  thecolab.source_url: "https://www.aa.co.nz/drivers/driver-licences/locations/"
  thecolab.allowed_domains: "www.aa.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# AA driver licensing locations in New Zealand

For personal, non-commercial use. Run from this skill directory with
Python 3.10+ and the repository library.

```bash
python3 scripts/cli.py --town Hornby
python3 scripts/cli.py --town Christchurch --json
python3 scripts/cli.py --town Kaitaia --json
python3 scripts/cli.py --region Canterbury --mobile --json
```

Search town labels and regions by substring. `--town` also matches a whole
comma-separated address component after the first, ignoring a trailing postcode
and optional “City” suffix. Region names accept either commas or slashes.
This finds suburb listings where the city appears only in the address. It
doesn't establish distance or city boundaries. Use `--region` for regional coverage.
Matching ignores case, apostrophes and macrons, treats dashes as spaces and
recognises Mt and Mount. Filters combine. Use `--mobile` alone for all mobile units.
Read the **whole listing** in order. A site may have separate licensing
hours, a lunch break, an earlier last transaction or conversion cutoff,
or a restricted service for one visit. A missing service note leaves
availability unknown. Booking text belongs to the source. Never book.

Report skipped outlets in `meta.notice`. A partial directory can miss matching towns.
Return the outlet, address, relevant restrictions and hours in
Pacific/Auckland, plus the [AA directory](https://www.aa.co.nz/drivers/driver-licences/locations/)
and retrieval time. The page has no update date. Mobile schedules may
include past dates or omit the year. Keep year labels and never infer
the next visit. Flag the separate holiday hours link when present.
No open-now, appointment availability or eligibility determination.

Under the [AA website terms](https://www.aa.co.nz/site-info/terms-and-conditions/website/),
viewing, downloading and printing are for personal non-commercial use
only. Commercial use requires AA’s prior written consent. Content is
owned by or licensed to the AA. See [source notes](references/source-notes.md).

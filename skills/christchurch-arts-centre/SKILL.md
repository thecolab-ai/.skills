---
name: christchurch-arts-centre
description: "Search the Christchurch Arts Centre calendar in New Zealand for events, exhibitions, concerts and markets by month, title, venue, category, listing text or admission label. Get exact dates, series spans and free or ticket labels. No session times, prices or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Te Matatiki Toi Ora The Arts Centre"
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
  thecolab.source_url: "https://www.artscentre.org.nz/whats-on"
  thecolab.allowed_domains: "www.artscentre.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch Arts Centre calendar

From this directory, list events from the [What's on page](https://www.artscentre.org.nz/whats-on).
Combine a month, admission label and text as needed. Text matches a
substring in the title, venue, category, admission label or short listing
excerpt. Check `matched_fields` for the reason a listing matched. A mention
in an excerpt may refer to a different venue or another event.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --month 2027-01 --admission free
python3 scripts/cli.py --search "Great Hall" --month 2027-03 --json
```

- Use Pacific/Auckland dates. The directory includes past entries. Check
  `date_state` and warnings before describing anything as upcoming.
- A month matches an explicit date or an overlapping span. Return the
  full schedule for each match. Distinguish series from individual shows.
  A span can cover days with no sessions. Never expand recurring wording.
- Report `month_unknown` titles separately. They lack reliable date bounds.
  Include partial warnings, skipped entries and the source and retrieval time.
  The calendar gives no overall update timestamp.
- Use `--admission free` for free entry. A category or text mention of
  “Free” alone is insufficient. Other labels are `"Buy tickets"` and
  `"No price"`. No price means unknown.
  Buy tickets is a listing label. It cannot confirm availability. Use the
  event URL for times, changes, admission conditions and access details.

© 2025 Te Matatiki Toi Ora The Arts Centre. The linked [terms and conditions](https://www.artscentre.org.nz/terms-and-conditions)
cover transactions and visitor information. No open licence or commercial
reuse permission was identified. Check permission for republication.
See [source notes](references/source-notes.md).

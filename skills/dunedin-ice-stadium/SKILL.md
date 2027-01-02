---
name: dunedin-ice-stadium
description: "Check Dunedin Ice Stadium's public ice skating hours, Friday Night Disco listings, posted closure notes, admission prices and equipment charges in New Zealand. Week labels omit the year. No bookings, confirmed opening status or private sessions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "dunedin"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Dunedin Ice Stadium"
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
  thecolab.source_url: "https://www.dunedinicestadium.co.nz/"
  thecolab.allowed_domains: "www.dunedinicestadium.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dunedin Ice Stadium

Use the [stadium homepage](https://www.dunedinicestadium.co.nz/) for public
skating hours or admission prices. Run from the repository root.

```bash
python3 skills/dunedin-ice-stadium/scripts/cli.py --day Tuesday
python3 skills/dunedin-ice-stadium/scripts/cli.py --day Friday --json
python3 skills/dunedin-ice-stadium/scripts/cli.py --prices
```

Omit the filter for all posted weeks. Use a weekday name or abbreviation
such as `Tues`. Use `--day disco` for Friday Night Disco alone. Friday
includes regular skating and Friday Night Disco as separate sessions.
Keep all closure notices and the exact week labels. The year is unknown.
Do not infer that a particular date is open. Gaps between displayed weeks
are possible. The separate booking calendar and hockey sessions are outside scope.

Hours are in Pacific/Auckland time. Prices are NZD. Preserve age, ID, family
and concession qualifiers and the source's per-person suffix `pp`.
Read `meta.equipment` for posted helmet, skate hire and skating aid terms.
An empty list means the terms are unknown. Report `skipped_count` and
`skipped` when an individual session time or price is unreadable.
No fee effective date or page update timestamp is shown.

JSON includes `results` and `meta` with source URL, UTC retrieval time, listed
and returned counts, warnings and notices. Paging covers only the single
homepage panel. Treat coverage as partial. Invalid choices exit 2, blocks 4,
network errors 5 and stale or changed panels 6. Report failures as unknown.

The [conditions of use](https://www.dunedinicestadium.co.nz/conditions-of-use)
apply to visiting patrons. The [terms page](https://www.dunedinicestadium.co.nz/terms-and-conditions)
is linked as conditions of sale. No open licence or commercial reuse grant
was identified. Check permission for republication. See [source notes](references/source-notes.md).

The stadium’s robots.txt signals search=yes, ai-input=yes and ai-train=yes.

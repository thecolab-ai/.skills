---
name: queenstown-shotover-jet
description: "Look up Queenstown, New Zealand Shotover Jet fares, family pass, child and infant rules, usual departures and check-in times by shuttle or self-drive. Excludes combos, live operation, seats and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "travel"
  thecolab.source_owner: "Shotover Jet"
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
  thecolab.source_url: "https://www.shotoverjet.com/prices/individual/"
  thecolab.allowed_domains: "www.shotoverjet.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Shotover Jet in Queenstown

Read [individual](https://www.shotoverjet.com/prices/individual/) and
[family](https://www.shotoverjet.com/prices/family-pass/) pass tables together.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py
```

Include the source links, UTC retrieval time, each pass's travel validity,
prices in NZD, passenger labels and [FAQ](https://www.shotoverjet.com/experience/faqs/)
conditions. The family label specifies the included children. Keep infant booking,
height and supervision conditions with any child fare. Never infer eligibility,
the height threshold on a given day or how infants count towards a family pass.

Give usual times in Pacific/Auckland with the Christmas exception and weather
qualification. Opening hours differ from the first and last trip. The booked
time is the ride departure. Distinguish the river base and the selected trips
with a complimentary shuttle. Preserve both check-in locations and lead times.
[Trip terms](https://www.shotoverjet.com/terms-and-conditions/) indicate late
check-in can forfeit a seat and online currency defaults to NZD.

Keep partial warnings. Skipped and expired fares are unknown. No discounts,
combos, daily operating status, reservations, payments or live quotes.

The [website terms](https://www.shotoverjet.com/website-terms-of-use/) reserve
rights to Ngāi Tahu Tourism Limited, require prior consent for reproduction or
adaptation, disclaim accuracy and generally concern services for NZ residents.
No open licence or commercial reuse grant found. Use for permitted factual lookups.

See [source notes](references/source-notes.md) and `scripts/provenance.py`.
Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.

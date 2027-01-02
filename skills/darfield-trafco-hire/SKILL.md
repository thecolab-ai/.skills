---
name: darfield-trafco-hire
description: "Look up Trafco Hire Centre’s NZD guide prices in Darfield, Canterbury, New Zealand. Find tool, digger, trailer and scaffold hire rates, extra charges and landscape supply prices. No availability, booking or cost estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "darfield"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Trafco Hire Centre Limited"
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
  thecolab.source_url: "https://trafcohire.co.nz/pricing.html"
  thecolab.allowed_domains: "trafcohire.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Trafco Hire Centre in Darfield

Search the [Darfield price list](https://trafcohire.co.nz/pricing.html) by
item, category or price notes. Every query word must match. Notes use
whole words so a weekly search excludes weekend-only rates. Omit
`--query` to see the whole page. A missing match gives an error.

```bash
python3 scripts/cli.py --query "tip truck"
python3 scripts/cli.py --query "portaloo weekend" --json
python3 scripts/cli.py --query "2.5 tonne digger" --json
python3 scripts/cli.py --query scaffold --json
python3 scripts/cli.py --query "garden compost"
```

- Searches accept common variants such as digger, chainsaw, scaffolding and
  8×5. Include the unit for an exact weight match, for example `2.5t`.
  Check the printed category because attachments can name the excavator.
- Quote these as NZD guide prices. Include the category, exact item,
  period, units, notes and link. The list has no effective date. Give
  the UTC retrieval time and flag that rates need confirmation with Trafco.
- Min is a minimum charge. A null means unlisted. Some equipment has a
  price only in Notes. Keep any kilometre charge or other qualifier.
  GST treatment and the hours in each period are unspecified.
  `meta.shop_hours` gives the published shop schedule where available.
  It does not establish hire periods or holiday hours.
- Scaffold rows name the hire period. Landscape prices preserve printed
  units, even if ambiguous. Do not infer units or calculate a bill.
- Report `meta.skipped` whenever `meta.partial` is true. Availability
  and reservations are outside this lookup.

[Trafco Hire Centre Limited](https://trafcohire.co.nz/pricing.html)
reserves all rights. No open licence identified.
See [source notes](references/source-notes.md).

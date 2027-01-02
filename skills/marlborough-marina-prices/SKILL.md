---
name: marlborough-marina-prices
description: "Find New Zealand marina prices in the Marlborough Sounds for Picton, Waikawa and Havelock, including casual daily berthage, annual and monthly rates and berth sizes. Excludes Waikawa Northwest, availability and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "marlborough"
  thecolab.category: "transport"
  thecolab.source_owner: "Marlborough Marinas"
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
  thecolab.source_url: "https://marlboroughmarinas.co.nz/picton/"
  thecolab.allowed_domains: "marlboroughmarinas.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Marlborough marina prices

Run from the skill folder. Each command reads all six price tables for one
marina in the Marlborough Sounds, New Zealand.

```sh
python3 scripts/cli.py picton --json
python3 scripts/cli.py waikawa
python3 scripts/cli.py havelock --json
```

Return the category (including minimum terms or exclusions), item or length,
NZD prices by period and table notes together. Lengths are in metres.
`annual_per_metre` is a yearly rate for each metre. Electricity notes use
cents per kWh. A blank cell becomes null, and POA means price on application.
Keep each period as printed. Monthly and annual prices may disagree,
particularly the 12 metre concrete berth at Picton. Preserve overlapping
length bands without deciding which one applies.

The effective date is unknown. The tables give no assurance about GST,
availability or current rates. No quotes, berth allocation, calculations or
bookings. Excludes Waikawa Northwest because its rate columns lack headings.
Havelock includes a distinct Elaine Bay section. The operator links Havelock
Marina at `/havelock-old/`. Check with the operator before relying on it.

Metadata includes the marina page URL, UTC retrieval, local time zone
(Pacific/Auckland), null effective date, totals and paging completeness for
the single page. Exit 2 means an unknown marina or invalid arguments, 4
blocked or limited access, 5 a network error and 6 unverified data.

The [operator](https://marlboroughmarinas.co.nz/) footer asserts copyright
© Marlborough Sounds Marina. No open licence was identified.
[robots.txt](https://marlboroughmarinas.co.nz/robots.txt) specifies
`search=yes,ai-train=no,use=reference`. Use for reference only, with attribution.
For the named training crawlers, robots.txt disallows automated access to this path; check that your use is allowed.
See [source notes](references/source-notes.md).

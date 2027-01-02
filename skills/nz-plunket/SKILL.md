---
name: nz-plunket
description: "Find New Zealand Plunket clinics, drop-ins, playgroups and parent groups by region and keyword for personal use. Returns addresses, hours text and links. No current opening or appointment guarantees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Whānau Āwhina Plunket"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.plunket.org.nz/plunket-near-me/"
  thecolab.allowed_domains: "www.plunket.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Plunket near me

For personal use. Run from this skill folder. List regions first, then use
the full picker name. Case, punctuation and macrons are ignored. An optional
keyword matches part of a listing name, group area or address.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --region Northland --keyword Kaikohe --json
python3 scripts/cli.py --region Northland --keyword "Kaikohe Plunket Clinic" --details --json
python3 scripts/cli.py --region Auckland --keyword "B4 School"
```

Searches read the whole selected region before filtering. The total is
before keyword filtering. Groups and clinics can share an address.
A null `area` means the directory lists no area for that service.
Keep phone options and appointment wording together. An unreadable phone
leaves the service searchable with a null phone. Report phone warnings and
skipped regions or services from `meta.notice`. A partial list cannot establish absence.

For one matching listing, `--details` reads the linked page for parking,
access, bathroom details and a notice headed “Christmas and New Year”.
Preserve separate dates for different services. A null value means unknown.
Other closures or notices may still appear on the linked page.

Quote directory hours as printed (local NZ time). Blank means unknown.
The [directory](https://www.plunket.org.nz/plunket-near-me/) has no update date.
**Individual pages may list closures missing from search results.** Include
the direct link, this warning and UTC retrieval time. Never use the listing
alone to say a service is operating today or accepting appointments.

Exit 2 means invalid input or no match, 4 blocked or limited access,
5 network failure, 6 changed or incomplete directory.

[Plunket terms](https://www.plunket.org.nz/terms-and-conditions/) reserve all
rights. Use and reproduction are permitted for personal use only. Other
uses, including commercial use, require prior written permission. MIT
covers the code. See [source notes](references/source-notes.md).

A verified empty listing exits 0 and includes a coverage warning.

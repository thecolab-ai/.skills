---
name: qld-kgari-barge-fares
description: "Queensland, Australia Mantaray barge fares from Inskip Point to K’gari (Fraser Island). Look up published one-way or return vehicle prices including GST, trailer measurements and surcharges. No ticket selection, availability or booking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "transport"
  thecolab.source_owner: "Mantaray Barges"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://mantarayfraserislandbarge.com.au/tickets/"
  thecolab.allowed_domains: "mantarayfraserislandbarge.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# K’gari barge fares

Read the [Mantaray Barges ticket lists](https://mantarayfraserislandbarge.com.au/tickets/)
for the Inskip Point crossing. The site refused connections from Europe
and New Zealand during verification. Run from an Australian connection.

```bash
python3 skills/qld-kgari-barge-fares/scripts/cli.py return
python3 skills/qld-kgari-barge-fares/scripts/cli.py one-way --json
```

- Quote the ticket and vehicle labels as shown. Fares are per vehicle
  including GST. The operator prints dollars, assumed AUD. Include the
  trailer measurement rule and incorrect ticket charges, payable to the
  deckhand. GST treatment of those extra charges is unknown.
- State the URL and UTC retrieval time. Effective date, page revision
  and freshness are unknown. Prices can change. Keep permit fees,
  vehicle eligibility, availability and booking totals out of scope.
- JSON counts both lists in `total` and the selected list in `returned`.
  No paging. Invalid input exits 2, blocked access 4, network failure 5
  and incomplete or changed ticket markup 6.

The [conditions of carriage](https://mantarayfraserislandbarge.com.au/conditions-of-carriage/)
warn that automated summaries can be inaccurate. The operator’s official
terms and prices at booking prevail. Mantaray Barges retains copyright.
No open licence or commercial reuse grant found. See
[source notes](references/source-notes.md).

---
name: nz-turoa-snow-report
description: "Read New Zealand’s Tūroa snow report for Mt Ruapehu. Get the dated ski area, lift, terrain park, eatery and service labels and reported snow in cm. Excludes road, weather, safety and live operating guarantees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "manawatu-whanganui"
  thecolab.place: "ruapehu"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Pure Tūroa"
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
  thecolab.source_url: "https://www.pureturoa.nz/snow-report"
  thecolab.allowed_domains: "www.pureturoa.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tūroa snow report

Read the latest [snow report](https://www.pureturoa.nz/snow-report) for Tūroa
on Mt Ruapehu, New Zealand.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py
```

Always give the report timestamp first, with Pacific/Auckland identified as
assumed local time, the source link and UTC retrieval time. Preserve the stale
warning for previous-day or over-six-hour reports. Off-season reports may be
months old. Current conditions remain unknown even with a recent update.

Report the ski area separately from individual facilities. Keep the notes
with each published label. Snow is in cm. Distinguish the last 24 hours and
seven days from the lower and upper bases. Quote the snow depth note for
measurement sites when present. A missing measurement is unknown.
Preserve partial warnings and list omitted items. This is a snapshot only.
No current opening guarantees, forecasts, road conditions or safety advice.

The [operator's terms](https://www.pureturoa.nz/terms-and-conditions) require
valid passes for lift users and reserve review of passes used commercially.
No open data licence or commercial reuse grant found. Read-only public report.
No account, bookings or transactions.

See [source notes](references/source-notes.md) and `scripts/provenance.py`.
Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.

A blank facility list has an unknown total. Other verified sections can still be returned as partial results. A report without any verified facilities exits 6.

---
name: nz-recognised-inspection-bodies
description: "Find which organisations WorkSafe New Zealand recognises to inspect cranes, pressure equipment (boilers, pressure vessels), pipelines, passenger ropeways (ski lifts, chairlifts) or petroleum equipment, or to verify their designs. Search by equipment, service (design verification, fabrication, in-service inspection), country, name or town. Includes overseas bodies. Does not cover building or vehicle inspectors, electrical inspectors, gas cylinder testing, individual certificates, prices or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "WorkSafe New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.worksafe.govt.nz/tools-registers-resources/registers/recognised-inspection-bodies/"
  thecolab.allowed_domains: "www.worksafe.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WorkSafe recognised inspection bodies

Run from the skill folder. Python 3.10+ standard library, no key. Add `--json` for machine-readable output.

```bash
python3 scripts/cli.py list --equipment Cranes --service "In-service inspections" --country "New Zealand" --json
python3 scripts/cli.py list --equipment "Passenger ropeways"
python3 scripts/cli.py list --service "Design verification" --country "New Zealand" --limit 0
python3 scripts/cli.py list christchurch --json
```

The CLI reads WorkSafe's whole
[register](https://www.worksafe.govt.nz/tools-registers-resources/registers/recognised-inspection-bodies/) each time.

- `--equipment`: Pressure equipment, Cranes, Passenger ropeways, Petroleum exploration & extraction, Pipelines.
- `--service`: Design verification, Fabrication, In-service inspections.
- `--country`: all countries unless given, with New Zealand first. Set it for local work.
- An unknown filter value is an error that lists the valid ones. Words must all be in the name or address.
- `--limit` defaults to 20. Use `--limit 0` for all. Check `meta.truncated`.

## Reading the answer

- `equipment` and `services` are separate lists. WorkSafe does not say that a body offers every service for every type of
  equipment. Tell the user to confirm the exact combination.
- The address is the body's office, often a PO box, not the area it serves.
- `meta.register_date` is null because WorkSafe publishes no update date.
- `meta.partial` means entries were skipped or not listed. Name them from `meta.skipped`.
- Contact people, phones and emails are left out on purpose. Send people to the register or the body's website.
- Do not recommend or rank bodies.

Dates are New Zealand calendar dates. `retrieved_at` is UTC and `retrieved_at_nz` is New Zealand time.
Errors use exit codes 2 (input), 4 (blocked), 5 (unavailable) and 6 (source changed).

Terms: [WorkSafe copyright](https://www.worksafe.govt.nz/about-us/about-this-site/copyright/) allows free, accurate reproduction
with the source and copyright acknowledged. Credit WorkSafe New Zealand.

See [source notes](references/source-notes.md). Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`.

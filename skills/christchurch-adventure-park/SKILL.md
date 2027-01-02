---
name: christchurch-adventure-park
description: "Look up Christchurch Adventure Park mountain bike and walking trail numbers, difficulty grades and displayed status labels in New Zealand, alongside the lift and park status board. No verified current access, safety assessment, hours or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Christchurch Adventure Park"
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
  thecolab.source_url: "https://christchurchadventurepark.com/bike/trail-information"
  thecolab.allowed_domains: "christchurchadventurepark.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch Adventure Park

Report only what the park displays. **The boards are undated. Current
access and safety are unknown.** Always give the trail label alongside
the separate TRAILS, LIFT and Uphill Track labels. Retain any conflicting
wording. Include both source URLs and both UTC retrieval times. Never
infer permission to ride or walk, hours, fire danger or conditions.

Run from the skill folder. No filters lists all numbered trails.
Combine a name fragment, an exact difficulty label and a trail number
as needed. Text filters ignore case and macrons.

```bash
python3 scripts/cli.py --name Puha --json
python3 scripts/cli.py --grade "Hiking Trail"
python3 scripts/cli.py --number 52 --json
```

[Trail Information](https://christchurchadventurepark.com/bike/trail-information)
provides the names, grades and individual labels. The
[park board](https://christchurchadventurepark.com/park-status) lists
facility labels. Both are unpaged. A missing number or a failed search
exits 2 and says nothing about closure. Partial coverage is always flagged.

The [park terms](https://christchurchadventurepark.com/terms-and-conditions)
cover park use and purchases. The footer identifies park marks as
trademarks of Leisure Investments NZ Limited Partnership. No open licence
or commercial reuse grant found. See [source notes](references/source-notes.md).

JSON uses `scripts/provenance.py`. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for fixture and live checks.

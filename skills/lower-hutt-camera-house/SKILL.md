---
name: lower-hutt-camera-house
description: "Look up Camera House film developing and scanning prices in Lower Hutt, New Zealand for 35mm, disposable cameras, 120, 110 and APS. Includes per-roll prices, print charges and online negative return options. No quotes, orders or turnaround estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.place: "lower-hutt"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Camera House NZ"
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
  thecolab.source_url: "https://www.camerahouse.nz/collections/film-developing"
  thecolab.allowed_domains: "www.camerahouse.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Camera House Lower Hutt

Read the [film processing price table](https://www.camerahouse.nz/collections/film-developing)
from this directory.

```sh
python3 scripts/cli.py 35mm
python3 scripts/cli.py 120 --json
python3 scripts/cli.py APS
python3 scripts/cli.py disposable --json
```

- Choose 35mm, 120, 110, APS or disposable. “35 mm” and “35–mm” work too.
  Disposable pricing requires the shop's FAQ to confirm the 35mm rate.
  Totals count process rows on the single page. Report any partial list
  with `meta.skipped_count` and the names in `meta.skipped`.
- `meta.scan_dimensions` contains published pixel sizes from the FAQ.
  Use only applicable sizes. Keep 120 frame sizes separate. A missing
  size is unknown.
- Keep the film, process and scan columns together. All listed options
  include developing. A dash (JSON null) means no price listed.
- Cite GST-inclusive NZD per roll, source link and UTC retrieval time.
  The list has no effective date so freshness is unknown. Include
  conditions and extras as shown, preserving per-order charges separately.
  No totals, quotes, order forms or turnaround estimates.
- Bad format exits 2, blocked access 4, network failure 5 and an
  unverifiable table 6.

## Terms

[Camera House terms](https://www.camerahouse.nz/policies/terms-of-service)
state prices are NZD including GST and require agreement to copy site
content for commercial use. No open licence identified. MIT covers the
code. See [source notes](references/source-notes.md).

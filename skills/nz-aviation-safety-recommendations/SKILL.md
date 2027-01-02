---
name: nz-aviation-safety-recommendations
description: "Find safety recommendations that New Zealand's Transport Accident Investigation Commission (TAIC) has issued after air accidents and incidents: who was asked to change what, the date, the exact wording and the inquiry behind it. Use for \"what has TAIC recommended to the Civil Aviation Authority recently\", recommendations to Airbus, Airways or Air NZ, drone or fire switch recommendations, or a number such as 029/26. Does not say whether a recommendation was accepted or carried out, and does not cover rail or maritime recommendations or CAA rules."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport Accident Investigation Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://taic.org.nz/inquiries-recommendations"
  thecolab.allowed_domains: "taic.org.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# TAIC aviation safety recommendations

```bash
python3 skills/nz-aviation-safety-recommendations/scripts/cli.py list --recipient CAA
python3 skills/nz-aviation-safety-recommendations/scripts/cli.py list --recipient Airbus --json
python3 skills/nz-aviation-safety-recommendations/scripts/cli.py list --from 2025-01-01 --to 2025-12-31 --limit 50
python3 skills/nz-aviation-safety-recommendations/scripts/cli.py list drones
python3 skills/nz-aviation-safety-recommendations/scripts/cli.py recommendation 029/26
```

- These are recommendations issued. The register does not say whether anyone accepted or
  carried them out, so do not imply either. For progress use `nz-taic-recommendation-progress`.
- `issued` is the issue date. It can be earlier than the inquiry's final report.
  `latest_data` is the newest issue date listed. `retrieved_at` is UTC.
- `--recipient` finds every recipient whose name holds those words. `recipients_matched` lists
  them. CAA also finds joint recommendations to "MOT & CAA". Names are TAIC's short forms.
- Many recommendations from before the CAA was set up in 1992 are under `--recipient "ATD MoT"`.
- Words must all appear in the summary. TAIC matches whole words, so "switch" misses
  "switches". Try both forms. `matched_elsewhere` counts records left out because TAIC matched
  them on other text.
- The list drops the end of long wording. Run `recommendation NUMBER` before quoting.
- Results run newest first and stop at `--limit` (10, up to 1000). When `more_available` is
  true, the list is not complete.
- Keep the leading zero in a number: 029/26, not 29/26.
- An empty list means no recommendation matched.
- Exit codes: 2 bad input or unknown name or number, 4 blocked, 5 source down, 6 source changed.

What happened in the accident itself: `nz-aviation-inquiries`.

[CC BY 4.0](https://taic.org.nz/copyright) unless TAIC says otherwise. Credit TAIC and keep
the context. TAIC says its material [must not be used in legal
proceedings](https://taic.org.nz/terms-and-conditions). See [source notes](references/source-notes.md).

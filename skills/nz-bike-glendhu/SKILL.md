---
name: nz-bike-glendhu
description: "Look up Bike Glendhu mountain bike trails near Wānaka, New Zealand by name. Read grade, length, climb or descent and published trail labels with park report context. Excludes real-time access, safety judgments and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "wanaka"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Bike Glendhu"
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
  thecolab.source_url: "https://bikeglendhu.co.nz/trails/"
  thecolab.allowed_domains: "bikeglendhu.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bike Glendhu trails

Read the [Bike Glendhu directory](https://bikeglendhu.co.nz/trails/) near Wānaka. The site refused a cloud server during testing. Run from a home connection. Use these commands from the skill folder.

```bash
python3 scripts/cli.py --name kakariki
python3 scripts/cli.py --name "Volume 2" --json
```

Omit `--name` for all trails. Names match a substring ignoring case, macrons and curly versus straight apostrophes. Unknown names exit 2. `meta.total` counts all listed trails and `returned` counts matches.

- Return the grade and published length with units. Report missing measurements as unknown. Preserve both climb and descent if given. The elevation text describes vertical movement, not an altitude.
- Quote the trail label with the park and mountain labels. Always give the Park Report date (`meta.latest_data`, New Zealand local date), separate `trail_report_heading` and UTC retrieval time. The heading can refer to a different day. Cards lack a separate timestamp. An Open label on a card cannot confirm access now, operating hours or safe conditions.
- The CLI checks the listed open count against the cards and warns when the Park Report is more than two calendar days old. Quote `meta.note` with the listings. See [source notes](references/source-notes.md).

[Bike Glendhu’s terms](https://bikeglendhu.co.nz/terms-conditions/) reserve intellectual property rights in passes. No open licence for trail data was found. Credit the park and check reuse permission. [robots.txt](https://bikeglendhu.co.nz/robots.txt) allows general search and disallows automated access to this path for several named bots. It specifies `ai-train=no`. Check that your use is allowed.

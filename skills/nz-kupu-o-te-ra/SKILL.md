---
name: nz-kupu-o-te-ra
description: "Look up today’s Kupu o te Rā, the te reo Māori word of the day in New Zealand, or a recent NZ date. Returns the published short English meaning and lesson link. Limited to the dated RSS window. No general translation or dictionary search."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Kupu o te Rā"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://kupu.maori.nz/feed.xml"
  thecolab.allowed_domains: "kupu.maori.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Kupu o te Rā

Read the [word of the day](https://kupu.maori.nz/) from its [RSS feed](https://kupu.maori.nz/feed.xml).
Give the NZ date, word, short meaning and lesson link. Preserve macrons and parenthesised endings.

```sh
python3 skills/nz-kupu-o-te-ra/scripts/cli.py --json
python3 skills/nz-kupu-o-te-ra/scripts/cli.py --recent
```

- Default to today in Pacific/Auckland. A missing entry for today fails. Never substitute yesterday's word.
- Use `--date YYYY-MM-DD` for one NZ date in the feed, or `--recent` for the whole current window, newest first. Other dates are unknown. Both accept `--json`.
- `total` counts items in the single RSS document. There is no older page. `latest_data` is the newest item's NZ date. `feed_built_nz` dates the feed itself. Retrieval is UTC. Report any stale warning.
- Credit Kupu o te Rā. The feed states copyright kupu.maori.nz. No open licence or commercial reuse grant identified. Link to the publisher for examples, grammar and context.

See [source notes](references/source-notes.md).

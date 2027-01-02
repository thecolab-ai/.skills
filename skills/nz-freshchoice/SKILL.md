---
name: nz-freshchoice
description: "Find New Zealand FreshChoice supermarket branches by town, address or postcode. Read the directory's displayed hours for today, phone, catalogue link and delivery or click-and-collect notes. No weekly schedules, live open status, prices or confirmed delivery zones."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Wholesale Distributors Limited"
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
  thecolab.source_url: "https://store.freshchoice.co.nz/change"
  thecolab.allowed_domains: "store.freshchoice.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# FreshChoice NZ directory

For personal use only. Run from this skill folder with Python 3 and no login.
Some cloud requests receive HTTP 403. If blocked, run from a home connection.
A block gives no information about the store.

```bash
python3 scripts/cli.py Barrington --json
python3 scripts/cli.py Kaikohe
python3 scripts/cli.py "Lake Hāwea" --json
```

Search the branch name and listed address, including postcode where
published. Matches are substrings ignoring case and macrons. Give a broader
term if there is no match. Use `--json` for structured output.

Keep the store's exact hours label and warning together. Times are local to
New Zealand (Pacific/Auckland). The site gives neither the date that “today”
refers to nor a last update (`update_date` is null). Retrieval time is UTC.
Avoid inferring holiday hours, a weekly pattern or an open-now answer.

Missing phone, service note, catalogue link and hours are null. A missing
service note leaves pickup and delivery unknown. Quote the listed area
restrictions and avoid promising delivery to a particular address.
See [source notes](references/source-notes.md) for directory coverage.

[Wholesale Distributors' terms](https://www.freshchoice.co.nz/terms-conditions/)
allow downloads for personal use. Other alteration, modification, reproduction,
transmission or distribution requires prior written consent. The
[robots.txt](https://store.freshchoice.co.nz/robots.txt) disallows automated
access to this path for several named bots including GPTBot and ClaudeBot.
Check that your use is allowed. Fixtures use trimmed markup with sample values.

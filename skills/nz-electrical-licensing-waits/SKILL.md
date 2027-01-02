---
name: nz-electrical-licensing-waits
description: "Look up how long the Electrical Workers Registration Board (EWRB) says electrician registration, a practising licence, a trainee limited certificate, an endorsed class, or an overseas or Trans-Tasman (TTMRA) application takes to process in New Zealand. Published standard times with the postal delay and holiday closure notice. Not for fees, renewals, checking whether someone is licensed, or the progress of one application."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Electrical Workers Registration Board"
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
  thecolab.source_url: "https://www.ewrb.govt.nz/resources-2/application-processing-timeframes/"
  thecolab.allowed_domains: "www.ewrb.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Electrical registration and licence processing times

Reads the one page where the Board publishes its
[application processing timeframes](https://www.ewrb.govt.nz/resources-2/application-processing-timeframes/).
Run from the skill folder:

```bash
python3 scripts/cli.py
python3 scripts/cli.py --application "practising licence" --json
python3 scripts/cli.py --group overseas
python3 scripts/cli.py --group ttmra --json
```

- `--group` is `nz` (trained in New Zealand), `overseas` or `ttmra` (Trans-Tasman mutual recognition, for example from Australia).
- `--application` takes words from the application name or category. Every word must match. With no match the
  error lists what the page publishes, so pick from that list.

## Answering

- Quote `full_text` with its unit. Working days, weeks and months are different units: do not convert them, add them
  up or work out a finish date.
- The overseas time starts only once the application is complete and ready to assess.
- Mention `meta.board_notes` (posted applications take longer) and `meta.site_announcement` (such as a holiday
  closure) when they are present.
- `practising licence` appears for both New Zealand and overseas applicants with different times. Say which is which.
- These are the Board's standard times, not a live queue. `meta.latest_data` is when the Board last changed the page,
  in New Zealand time. Give it with the source link and `meta.retrieved_at` (UTC).
- If `meta.partial` is true, say so and name the entries in `meta.skipped`.

Exit codes: 2 no such application or bad option, 4 blocked, 5 site unavailable, 6 page changed.

© Crown copyright. The Board allows [free reuse](https://www.ewrb.govt.nz/about-us/copyright/) with the source and
copyright acknowledged. Parser details are in [source notes](references/source-notes.md).

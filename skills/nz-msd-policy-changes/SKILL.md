---
name: nz-msd-policy-changes
description: "What has changed in Work and Income (WINZ/MSD) policy: benefits, allowances, how income and assets are treated, residence rules, medical reviews, student support. Lists the official changes to MSD's public policy manual by date or topic, this week or back to 1999, with links to the changed pages. Use for \"what's new at Work and Income\" or \"has the rule on X changed\". Not for current rates (use winz-rates-nz), benefit numbers (use msd-benefits-nz), news coverage or service outages."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Ministry of Social Development"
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
  thecolab.source_url: "https://map.workandincome.govt.nz/map/changes/map-changes.html"
  thecolab.allowed_domains: "map.workandincome.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# MSD policy changes

Reads the change lists in [MAP, Work and Income's public policy manual](https://map.workandincome.govt.nz/map/index.html):
"What's new" on the front page and the [archive by year](https://map.workandincome.govt.nz/map/changes/map-changes.html).
Run from this skill directory.

```bash
python3 scripts/cli.py changes
python3 scripts/cli.py changes --days 60 --json
python3 scripts/cli.py changes --since 2026-11-01 --until 2026-11-30 --json
python3 scripts/cli.py changes --since 2024-01-01 --match "cash asset" --json
python3 scripts/cli.py changes --since 1999-01-01 --until 1999-12-31
```

With no options it covers today and the previous 6 days in New Zealand time. `--days` includes the end date, which cannot be in the future. A request can span up to six
calendar years. `--match` keeps changes that hold every word in the topic or text, so try one
plain word first. `--limit` is 50 unless raised (up to 500).

## Reporting the answer

- `change_date` is the day MSD listed the change to the manual. It is not always the day a rule
  began. Read the text for "from" or "effective" dates. `dates_in_text` lists every date
  mentioned, for whatever reason.
- Keep MSD's own wording. "Clarified", "removed out-of-date information" or "a link was added"
  does not mean that entitlements changed.
- The entry is a summary. Open the page in `links` for the rule itself.
- An empty result means no change matched the dates and any word filter. Give the newest one, in `latest_data`.
- Do not say how a change affects one person. Work and Income decides that.
- Entries before 2007 mostly have no topic, and links in old entries may be dead.

`meta.partial` is true when a page could not be read (`failed`), a date could not be read
(`unreadable_dates`) or the list was cut by `--limit` (`truncated`). Exit codes: 2 bad input,
4 blocked or rate-limited, 5 unavailable, 6 page changed.

Reuse: [CC BY 4.0](https://www.workandincome.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html),
attribute the Ministry of Social Development. Layout details are in [source notes](references/source-notes.md).

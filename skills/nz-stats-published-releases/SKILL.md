---
name: nz-stats-published-releases
description: "What Stats NZ has already published: its news stories and statistical releases by date and topic, with Stats NZ's own one-line summary and link. Use for 'what did Stats NZ publish this week', 'latest Stats NZ figures on jobs, prices or migration', 'when did the last GDP release come out', and to read one story or release with its downloads and next release date. Looks back as far as Stats NZ lists. Not a calendar of coming releases (use nz-stats-release-calendar) and not data tables or time series (use stats-nz)."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Stats NZ"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "1h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.stats.govt.nz/news/"
  thecolab.allowed_domains: "www.stats.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Stats published releases

Read the [news](https://www.stats.govt.nz/news/) and [information release](https://www.stats.govt.nz/information-releases/) lists of Stats NZ, and the pages they link to.

```bash
python3 skills/nz-stats-published-releases/scripts/cli.py published --days 14 --json
python3 skills/nz-stats-published-releases/scripts/cli.py published --days 30 --topic "Employment and unemployment" --topic "price index" --topic Migration
python3 skills/nz-stats-published-releases/scripts/cli.py published --from 2026-11-01 --to 2026-11-30 --kind news
python3 skills/nz-stats-published-releases/scripts/cli.py published --days 100 --match "gross domestic product" --kind release
python3 skills/nz-stats-published-releases/scripts/cli.py topics
python3 skills/nz-stats-published-releases/scripts/cli.py read /news/fuel-prices-fall-in-november/
```

- `published` lists what came out in a date window, newest first. The default is the last 7 days, news and releases. Repeat `--kind` for `news`, `release`, `experimental`, `indicator` or `report`
- `--topic` uses Stats NZ's own topic names. Repeat it to widen the answer. There is no topic called "jobs" or "prices": use `Employment and unemployment`, `Labour market`, `price index` (four topics) or `Migration`. `topics` lists all of them
- `--match` keeps entries whose title or summary has all the words. It searches only the window you asked for
- `read` returns the page's text by section, tables as rows, download links and the next release date

## Read the results correctly

- `published` is New Zealand time. Most releases come out at 10:45 am
- `summary` and page text are the publisher's words. Quote them with the link, and do not compute new figures from them
- An empty list for a quiet week, such as late December, is a real answer. `newest_listed` then gives the last item before the window ended
- News stories often cover the same figures as a release on the same day. Do not count them as two findings
- Topics are set by Stats NZ and overlap. A general snapshot can appear under Migration
- A summary may be general ("SPI provide monthly price changes ...") and hold no figure. Use `read` for the figures

## Limits

- Stats NZ lists 1,200 entries at most for any filter, which reaches back to about July 2022 for releases alone. An old window is found by halving the list, which takes up to eight extra page reads. If a window goes past that point, or needs more than `--max-pages` pages of 12, `complete` is false and a warning says where the list stops
- `read` leaves out charts, media and staff contacts, and names the charts it left out
- [robots.txt](https://www.stats.govt.nz/robots.txt) asks for 10 seconds between requests, so each list page takes about 10 seconds. Pages are kept for up to one hour in `$XDG_CACHE_HOME/thecolab-stats-nz` (default `~/.cache`). `retrieved_at` gives the time of the read
- Licence: [CC BY 4.0](https://www.stats.govt.nz/about-us/copyright/) unless otherwise stated. Attribute Stats NZ

See `references/source-notes.md` for filters and fields. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).

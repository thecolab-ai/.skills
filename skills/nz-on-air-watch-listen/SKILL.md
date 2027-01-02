---
name: nz-on-air-watch-listen
description: "Find where to watch or listen to New Zealand funded shows, documentaries, drama, comedy, podcasts, music, games and journalism picked by NZ On Air. Returns the title, release listing date and link to the streaming service, such as TVNZ+, ThreeNow, YouTube or Sky Go. Not a TV guide, a full catalogue, or proof a title is still streaming."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "NZ On Air"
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
  thecolab.source_url: "https://www.nzonair.govt.nz/watch-and-listen/"
  thecolab.allowed_domains: "www.nzonair.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ On Air Watch & Listen

Run from this skill's folder. Python 3 standard library, no key.

```bash
python3 scripts/cli.py latest --json
python3 scripts/cli.py categories
python3 scripts/cli.py category Documentary --page 2 --json
python3 scripts/cli.py find "Country Calendar" --json
python3 scripts/cli.py find "Happiness" --category Comedy
```

- `latest` reads the front page: the newest titles and a few highlights from each category. It is not the full listing.
- `category` reads one page, 16 titles, newest first. Follow `meta.next_page` for more.
- `find` matches the start of words in titles, ignoring case and macrons. Without `--category` it reads every category page, about 30 requests and 15 seconds.

Each result has `title`, `listed_date`, `service` (null when the host has no common name), `host`, `url`, `also_on` and `categories`.

## Reading the answer

- `listed_date` is the date NZ On Air shows on the card, in New Zealand time. It is not a broadcast or expiry date.
- This is a selection chosen by NZ On Air. A title that is missing may still be funded or streaming. An empty `find` is a successful answer with that note.
- A link does not prove the title is still available, free, or viewable from a given place. Say so when passing on an older link.
- The same series can appear several times with different dates. Give the newest first.
- When `meta.partial` is true, say how many cards were skipped and name them from `meta.skipped`.
- Exit codes: 2 unknown category or page, 4 blocked, 5 site down, 6 page changed.

For amounts of funding use `nz-on-air-funding`. For broadcast times use `nz-tv-guide`.

Credit "© NZ On Air" with the source link. Its [terms](https://www.nzonair.govt.nz/copyright-and-terms-use/) allow free, accurate reproduction and exclude producer photos and video.

See [source notes](references/source-notes.md) for page details. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (two live answers).

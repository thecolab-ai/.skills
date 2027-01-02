---
name: au-abc-recently-played
description: "Look up songs recently played on ABC Australia's triple j, Double J or triple j Unearthed. Returns artists, titles, releases and play times for the latest 25 entries. No audio, live stream, regional relay or archive search."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Australian Broadcasting Corporation"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://music.abcradio.net.au/api/v1/plays/search.json?station=triplej&limit=25"
  thecolab.allowed_domains: "music.abcradio.net.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ABC recently played music

Run from the skill folder with Python 3.10+, network access and system time
zone data. Choose one station.

```sh
python3 scripts/cli.py triplej
python3 scripts/cli.py doublej --json
python3 scripts/cli.py unearthed --json
python3 scripts/cli.py "triple j" --search "Like A Version" --json
```

- Match a listener's question against the artist, title and play time on
  [triple j](https://www.abc.net.au/triplej/featured-music),
  [Double J](https://www.abc.net.au/listen/doublej/featured-music) or
  [triple j Unearthed](https://www.abc.net.au/triplejunearthed/recently-played).
  The most recent verified play comes first. This cannot confirm what is
  playing now or when a local relay aired it.
- Station names with spaces also work. `--search` matches a substring of the artist or title locally, ignoring case, accents, quote styles and dash variants. A miss covers only the requested page. `meta.latest_data` is the newest verified play on that page, even after filtering.
- Report `release_title` and `release_year` as ABC metadata. When `release_source` is `recording`, identify this as the first release listed for the recording. A release can be a single. `australian_artists` lists artists ABC explicitly flags as Australian, including featured artists. An empty list leaves nationality unknown.
- Quote the station, source URL, play time and UTC retrieval time.
  JSON includes UTC and Australia/Sydney (AEST or AEDT). The displayed
  day may differ from the listener's date.
- Only the first 25 logged plays are requested. Report skipped positions
  and partial coverage. A missing title may have played outside this window.
  The source total may be capped. No browsing older pages, audio or lyrics.
- Exit 2 means invalid station, arguments or a local filter miss on a readable page, 3 missing time zone data,
  4 blocked, 5 unavailable and 6 unverifiable data. Report any age warning.

© Australian Broadcasting Corporation. [ABC Terms of Use, section 4](https://help.abc.net.au/hc/en-us/articles/360001548096-ABC-Terms-of-Use)
limit content to personal, non-commercial use. Reproduction, republication
and modification require permission unless otherwise allowed by the
applicable House Rules. See [source notes](references/source-notes.md).

A verified list with zero plays exits 0. Check the source before assuming there are none.

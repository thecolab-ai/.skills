---
name: nz-audiovisual-archive
description: "Search New Zealand's Ngā Taonga Sound & Vision archive for radio, film and television catalogue records, years, reference numbers, online flags and record links. No media downloads, rights clearance or playback verification."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Ngā Taonga Sound & Vision"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.ngataonga.org.nz/search-use-collection/search/search-results/"
  thecolab.allowed_domains: "www.ngataonga.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ngā Taonga audiovisual archive

Search [the collection](https://www.ngataonga.org.nz/search-use-collection/search/) for public records. Give the item title, reference, medium, year if stated and link.

```sh
python3 skills/nz-audiovisual-archive/scripts/cli.py "Whale Rider" --json
python3 skills/nz-audiovisual-archive/scripts/cli.py "Whale Rider" --page 2 --json
python3 skills/nz-audiovisual-archive/scripts/cli.py "Whale Rider" --online
```

- Enter keywords or a reference (1–120 characters). Results can include related broadcasts, stills and publicity materials. Report any `closest_matches` warning. Check references before identifying a particular work.
- Searches preserve straight quotes, apostrophes in names and ordinary hyphens. The catalogue can return different results for each spelling. Smart quotes around titles are removed, accents are folded and typographic dashes become spaces except in reference codes. Use `--verbatim` to send the original query with only outer whitespace trimmed. The source URL shows the submitted terms. Include `other_title` when useful.
- One ranked page per request. Report `page`, `pages` and `total`. Use `next_page` until null when more records are needed. `paging_complete` means the request covered every record. Space requests at least five seconds apart.
- `online_total` and `all_total` count flagged and overall matches across the search. With `--online`, zero flagged items can coexist with other matches.
- If `partial` is true, report `skipped_count` and the references or positions in `skipped`. The source total includes those records.
- `--online` requires the archive's online flag. An online item may be a clip or image. Playback, supply and permissions are unknown. This skill never fetches media.
- The item year can be unknown. No catalogue refresh date is provided. Retrieval time is UTC.
- [Terms of use](https://www.ngataonga.org.nz/terms-of-use/) reserve rights in all works. The archive is a custodian and may require rightsholder permission for access. No commercial reuse grant assumed. Follow the [rights information](https://www.ngataonga.org.nz/search-use-collection/rights-requesting/).

See [source notes](references/source-notes.md).

Robots.txt blocks several named crawlers including ClaudeBot and Bytespider and specifies five seconds between requests for several other agents.

A verified empty listing exits 0. No records listed for this search. Other holdings are unknown.

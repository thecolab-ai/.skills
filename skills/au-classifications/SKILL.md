---
name: au-classifications
description: "Check recent Australian film and computer game classifications and consumer advice, or look up a specific Australian Classification title page by slug. Feeds exclude RC and X 18+ and do not search the full archive."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Australian Classification"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.classification.gov.au/rss-feeds"
  thecolab.allowed_domains: "www.classification.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Classification decisions

From the skill folder, read one public feed or an exact title record.

```bash
python3 scripts/cli.py films --json
python3 scripts/cli.py games
python3 scripts/cli.py title footy-bash-0 --json
```

- The [RSS feeds](https://www.classification.gov.au/rss-feeds) cover a
  limited set of decisions and exclude Refused Classification and X 18+.
  Films include streaming programmes. Optional `--contains` searches the
  chosen feed only. It ignores case, accent marks and quotes, normalises
  dashes and matches both “favourite” and “favorite”. You can omit trade
  marks from a title or search for a symbol like ™ on its own.
  No match leaves the rating unknown.
  Each unpaged response gives the returned count and total listed.
  Report any skipped titles and positions. `partial` signals unreadable
  or repeated entries, distinct from `partial_coverage` for archive limits.
  Match counts and latest publication refer only to readable entries.
  No verified match in a partial feed exits 6. A complete feed without
  a match exits 2.
- For an exact lookup use the returned `slug` or the text after `/titles/`
  in an Australian Classification URL. Do not construct it from the name.
  Some feed links give HTTP 404. Treat their detail records as unavailable.
- Use the supplied credits and production year to distinguish releases.
  Where available, title pages also include version, duration, country,
  language, alternative titles and `content_notes` by topic. A missing note
  does not establish that the content is absent.
- Give the title, classification wording, consumer advice, category,
  media type, source link and UTC retrieval time together. Preserve
  separate editions and any “Not Specified” labels. A feed's publication
  time is UTC. The title page gives the actual classification date
  without a time zone and the classification number. Neither date
  establishes that this is the latest version.

© Commonwealth of Australia. The linked [copyright notice](https://www.infrastructure.gov.au/copyright)
specifies attribution and CC BY 4.0 for identified material. Check coverage
and third-party rights before redistribution or commercial use. No open
licence marking was verified on the RSS entries.

See [source notes](references/source-notes.md).

The site’s robots.txt excludes /search/ but allows the feeds and title pages used here.

Both category feeds returned 20 decisions. An intact category channel with no items exits 0. Classification remains unknown.

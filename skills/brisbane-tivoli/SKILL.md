---
name: brisbane-tivoli
description: "Read The Tivoli Brisbane, Australia gig guide for concerts, comedy and other shows in Fortitude Valley. Find titles, bylines, dates and ticket labels. Look up one show's sessions, age labels and advertised price. No live inventory or booking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "The Tivoli"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://thetivoli.com.au/events"
  thecolab.allowed_domains: "thetivoli.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The Tivoli Brisbane gig guide

Read the [Upcoming Events](https://thetivoli.com.au/events) page for
The Tivoli, Fortitude Valley. Run from this skill directory.

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py --title Waylon
python3 scripts/cli.py --title "Jason Cheny" --details --json
python3 scripts/cli.py --search "Caligula’s Horse"
```

- Omit filters for the whole page. `--title` matches a fragment of the
  printed title, including any country label. `--search` also checks
  bylines, which can include support acts. Both accept `and` for `&`
  and ignore case, accents, quotes and dash styles.
- Add `--details` when one show matches. Cite its `url` for the printed
  `performances`, `price` and `info`. Report each session separately,
  distinguish doors from start times, and preserve age and area conditions.
  Keep price qualifiers such as “From”. Missing details are unknown.
- Report each show title, byline when given, event link and every
  `date_lines` entry separately. Dates use Brisbane time (AEST, UTC+10).
  Repeated dates may have different ticket labels. Preserve ranges,
  cancellations and sold out wording. A missing label means unknown
  availability. Do not infer show times, daily sessions or live stock.
- Include the source URL and UTC retrieval time. The page has no known
  revision date. Report `total` shows found before filtering, `returned`,
  any `skipped` shows or sessions and partial flag. Flag mixed past and upcoming dates
  when `includes_past_dates` is true.

The Tivoli’s [Privacy & Terms](https://thetivoli.com.au/terms-and-privacy)
restrict downloading and reprinting to personal, non-public,
non-commercial use. Organisations may use material internally for
educational or other non-commercial purposes unless otherwise permitted.
Do not manipulate or alter content. Copyright belongs to The Tivoli
or other rights holders. See [source notes](references/source-notes.md).

A guide without event cards exits 6. The venue has no verified empty listing message.

---
name: vic-park-conditions
description: "Search Parks Victoria’s changed conditions list for park, track, road or campground closures and works in Victoria, Australia. Returns the published notices. No live emergency warnings, availability or safe access assessment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Parks Victoria"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.parks.vic.gov.au/coc-listing"
  thecolab.allowed_domains: "www.parks.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Parks Victoria changed conditions

From this directory, search the statewide [changes of conditions listing](https://www.parks.vic.gov.au/coc-listing).

```bash
python3 scripts/cli.py --park "You Yangs" --json
python3 scripts/cli.py --park Grampians --keyword "Red Gum"
python3 scripts/cli.py --keyword "Oberon Bay" --json
```

- Both filters match part of the text, ignoring case. `--park` searches names
  and `--keyword` searches notice titles and bodies. Use both to narrow results.
  Omit both to read in listing order.
- Keep the park name, full wording, dates, exceptions and source link together.
  Check `links` for maps and other attachments. Linked content is not fetched.
  Notices can repeat across parks or share titles.
- State the UTC retrieval time. The listing has no reliable overall update time.
  Preserve dates in the text, including older and planned works. Local times
  follow Victoria (Australia/Melbourne, AEST or AEDT).
- Report the number shown and matched. `--limit` accepts 1–100 (default 20).
  `paging_complete` refers to reading the entire list. `truncated` indicates
  matches omitted from the answer.
- An absent notice does not establish access. Do not infer open, closed or safe
  status beyond the notice or use this as a live incident feed.

## Source and reuse

[Parks Victoria's legal notice](https://www.parks.vic.gov.au/legal) gives the attribution
**© Parks Victoria 2019** under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
excluding images, branding and third-party material. Identify changes when reusing.
The CLI filters notices and normalises whitespace. The fixture trims a listing.
See [source notes](references/source-notes.md) for parsing and test scripts.

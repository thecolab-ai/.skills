---
name: nz-wellington-harbour-directions
description: "Read the harbourmaster's directions Greater Wellington Regional Council has published for Wellington Harbour and the south coast. Lists each direction with its number, subject, publication date and whether it is on the council's in-force page, and gives the full text of one from its PDF, picking out the sentences that say when it applies. Use for what harbourmaster directions are there in Wellington, how far off the south coast must the Cook Strait ferries stay, deep-draft and Falcon Shoal shipping track changes, loading logs on deck, or large ships entering the harbour. Reports published wording only. Does not decide whether a direction applies to a vessel or day, and does not cover the navigation bylaws, live navigation warnings, weather, tides, ferry timetables, or other harbours (use auckland-notices-to-mariners, marlborough-harbour-notices or hawkes-bay-harbour-notices)."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.category: "transport"
  thecolab.source_owner: "Greater Wellington Regional Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "high"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.gw.govt.nz/environment/harbours-and-coasts/harbourmaster-directions/"
  thecolab.allowed_domains: "www.gw.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Wellington harbourmaster's directions

What Greater Wellington Regional Council has published on its harbourmaster's directions page and in its document library. No key or login.

```bash
python3 skills/nz-wellington-harbour-directions/scripts/cli.py list
python3 skills/nz-wellington-harbour-directions/scripts/cli.py list --all --json
python3 skills/nz-wellington-harbour-directions/scripts/cli.py read 6/2026
python3 skills/nz-wellington-harbour-directions/scripts/cli.py read 1C/2023 --json
```

`list` gives the directions on the council's page headed "The following Directions are in force". `--all` adds directions that only the document library still holds. `read` gives the text of one, by its number.

## Read this before answering

- **On the page is not the same as applying today.** Direction 6/2026 covered one afternoon, 14 November 2026, and was still on the in-force page on 30 December. Always read the direction and give `statements_about_timing` with the answer.
- `on_in_force_page: false` means the library has the file and the page does not list it. The council does not say there whether it was replaced, withdrawn or has run out. Do not say which. A null value means the in-force page could not be fully read, so membership is unknown.
- The number's year is when the direction was first made. A letter marks a later version: 1C/2023 was published in November 2026. `published` is the council's publication date, and `dated` is the date written in the direction, when there is one.
- `statements_about_timing` holds the sentences with a date, or words such as "until" or "takes effect". It can miss one or include background, so `text` is what counts. An empty list does not rule out timing conditions.
- Charts and drawings are not in the text. `pages_with_pictures` includes letterheads. `pages_not_fully_read` lists pages that are mostly a drawing; open `file_url` for those.
- `latest_data` is when the council last updated the page, in New Zealand time.
- `complete: false` means an entry, a page, a file link or the library could not be read; `note` says which.

Never turn this into advice to sail or not to sail. Send people to the direction itself, and to the harbourmaster or Wellington Harbour Radio.

Council material is CC BY 4.0 unless marked otherwise ([terms](https://www.gw.govt.nz/your-council/legal/)); credit Greater Wellington Regional Council. Source details are in `references/source-notes.md`. Tests are `scripts/test_contract.py` and `scripts/smoke_test.py`.

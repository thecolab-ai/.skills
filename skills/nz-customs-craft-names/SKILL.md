---
name: nz-customs-craft-names
description: "Check the exact ship, vessel or aircraft name or flight number that New Zealand Customs has on its craft names list, for an import or export entry. Use for questions such as is MAERSK WELLINGTON or NZ1 on the Customs craft list, how is this ship's name spelt for Customs, or which registered names start with a word. The list is updated daily. Not for ship arrivals, schedules, flight status, vessel tracking, IMO numbers or container tracking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "trade"
  thecolab.source_owner: "New Zealand Customs Service"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.customs.govt.nz/business/import/lodge-your-import-entry/craft-names-and-flight-numbers"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Customs craft names and flight numbers

Customs says an entry "must exactly match the craft name or flight number to be accepted".
This reads the full list Customs publishes and shows how a name is written there.

```bash
python3 skills/nz-customs-craft-names/scripts/cli.py find "MAERSK WELLINGTON"
python3 skills/nz-customs-craft-names/scripts/cli.py find NZ1 --match exact --json
python3 skills/nz-customs-craft-names/scripts/cli.py find "maersk w" --match starts --limit 20
```

Each result has `name`, exactly as published, and `match`:

| `match` | Meaning |
|---|---|
| `exact` | The same characters as were typed |
| `same letters` | Differs only in case, spaces or punctuation: the published form is the one Customs lists |
| `zeros differ` | A flight number listed with other leading zeros, such as `NZ001` for `NZ1` |
| `starts` | The published name starts with the text, whatever its case, spaces or punctuation |
| `contains` | The text is somewhere in the published name |

- `--match any` is the default and gives all of them, closest first. `exact` and `starts`
  narrow it. `exact` gives only that row, `starts` leaves out `contains`.
- Text shorter than three letters or digits needs `--match exact`, as many short codes exist.
- `--limit` is 50 by default. `meta.total` counts every match.

## Reading the answer

- Copy `name` character for character. `NZ1` and `NZ001` are separate entries, and
  qualifiers such as `MAERSK WIND (CURRENT)` are part of the name. When several forms are
  listed, show them all and do not choose.
- The list has names only. It does not say whether an entry is a ship or a flight, whether
  it is on its way, or which voyage it belongs to.
- `times_listed` is above 1 where Customs repeats a line.
- No exact match means the name was not in the file at that time. Customs' page says who to
  contact to have a missing craft added.
- `latest_data` is when the file was last written, in New Zealand time, taken from the web
  server. The file has no date of its own. If the server gives none, a note says so.

See `references/source-notes.md` for the file format.

## Terms

Customs publishes this under the [Creative Commons Attribution 4.0 licence](https://creativecommons.org/licenses/by/4.0/):
[copyright](https://www.customs.govt.nz/about-us/about-this-website/copyright) and
[terms of use](https://www.customs.govt.nz/about-us/about-this-website/terms-of-use).
Keep this attribution: "This work is based on/includes New Zealand Customs data which is
licensed by New Zealand Customs Service for re-use under the Creative Commons Attribution
4.0 International licence." Logos and third-party material are not covered. Customs says
the site is general information, not legal advice, and may change without notice.

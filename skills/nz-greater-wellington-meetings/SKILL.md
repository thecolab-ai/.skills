---
name: nz-greater-wellington-meetings
description: "Find Greater Wellington Regional Council (GWRC) meetings and papers. Lists upcoming, past or one month's council and committee meetings and workshops with date, New Zealand start time, venue and cancelled flag, including Public Transport, Regional Transport, Environment and Climate, Finance Risk and Audit, Te Tiriti o Waitangi Komiti, Emergency Management and Whitireia Board. Opens one meeting for its order paper, extra papers and recording link, and searches published minutes, order papers and workshop agendas by committee or meeting date. Use for when does the regional council next meet, is the transport committee meeting cancelled, or minutes of the 15 October public transport committee. Gives links and dates; it does not search inside papers or say what was decided. Does not cover Wellington City, Hutt, Porirua, Kāpiti or Wairarapa district councils (use nz-council-meetings), information request responses, or bus and train times."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington"
  thecolab.category: "government"
  thecolab.source_owner: "Greater Wellington Regional Council"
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
  thecolab.source_url: "https://www.gw.govt.nz/your-region/events-and-meetings/"
  thecolab.allowed_domains: "www.gw.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Greater Wellington meetings

Dated meetings, workshops, order papers and minutes from Greater Wellington Regional Council's own calendar and document library. No key or login.

```bash
python3 skills/nz-greater-wellington-meetings/scripts/cli.py meetings --kind meeting --limit 5
python3 skills/nz-greater-wellington-meetings/scripts/cli.py meetings --committee "public transport" --limit 4 --json
python3 skills/nz-greater-wellington-meetings/scripts/cli.py meetings --month 2026-12
python3 skills/nz-greater-wellington-meetings/scripts/cli.py meetings --past --kind meeting --limit 3
python3 skills/nz-greater-wellington-meetings/scripts/cli.py meeting council-meeting-38
python3 skills/nz-greater-wellington-meetings/scripts/cli.py documents --type minutes --committee "public transport" --limit 3
python3 skills/nz-greater-wellington-meetings/scripts/cli.py documents --type order-paper --meeting-date 2026-12-17 --json
python3 skills/nz-greater-wellington-meetings/scripts/cli.py documents --type minutes --from 2026-12-01
```

## Commands

- `meetings` lists upcoming entries, soonest first. `--past` gives the newest past ones and `--month 2026-11` gives a whole month, which is the quickest way to look back. `--kind meeting` or `workshop` narrows it.
- `meeting` takes a `url` from that list, or its last part, and gives the papers and the recording link when the council has attached them.
- `documents` needs `--type minutes`, `order-paper` or `agenda`. `--committee` searches titles. `--meeting-date` checks both titles and file names. `--from` and `--to` are publication dates. None of these reads inside the PDFs, so a topic such as "fares" cannot be searched for: find the meeting, then open its papers.

`--committee` needs the words in the order the name has them, ignores accents and punctuation, and understands FRAC, CDEM, RTC and WRLC. "transport" finds the Public, Regional and older Transport Committees. The Civil Defence Emergency Management Group is now the Wellington Region Emergency Management Committee, so search `emergency management` for both.

## Reading the answer

- `starts` has the New Zealand offset for that day. When it is null the council gave a date but no time.
- `cancelled` and `postponed` come from words in the title. Say so plainly when `cancelled` is true. A false value means only that the title does not say it.
- `complete` is false when more entries match, when only part of the calendar was read, or when a record could not be read. `note` says which. `read_from` and `read_to` give the calendar dates covered.
- An empty list with `complete: true` is a real "none listed".
- `minutes_status` is the council's own word, confirmed or unconfirmed. Unconfirmed minutes can still change.
- `check` appears when a title and its file name give different meeting dates. The council does sometimes attach the wrong file, so pass this on.
- A calendar list has no `latest_data`, because the council does not date it. An event page gives its last update.

Early public notice, not certainty: meetings move and papers arrive late. Point people to the event page before they travel, and to its text for how to ask to speak.

Council material is CC BY 4.0 unless marked otherwise ([terms](https://www.gw.govt.nz/your-council/legal/)); credit Greater Wellington Regional Council. How the pages behave is in `references/source-notes.md`. Tests are `scripts/test_contract.py` and `scripts/smoke_test.py`.

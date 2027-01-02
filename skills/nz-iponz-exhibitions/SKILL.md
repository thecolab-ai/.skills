---
name: nz-iponz-exhibitions
description: "Was a New Zealand trade show, field days, science fair, student design show or other industrial or international exhibition officially notified in the IPONZ Journal, with its location, notified period, Journal number and publication date. Search about 700 notifications since 2001 by event name, place, event year or Journal issue. Not an events calendar or ticket guide, and no view on whether showing an invention or design there protects it or affects a patent."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Intellectual Property Office of New Zealand"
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
  thecolab.source_url: "https://www.iponz.govt.nz/about-iponz/the-journal/notified-industrial-or-international-exhibitions/"
  thecolab.allowed_domains: "www.iponz.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Exhibitions notified in the IPONZ Journal

Searches IPONZ's [list of notified industrial or international exhibitions](https://www.iponz.govt.nz/about-iponz/the-journal/notified-industrial-or-international-exhibitions/)
live. Run from the skill folder.

```sh
python3 scripts/cli.py search fieldays --event-year 2027 --json
python3 scripts/cli.py search "science and technology" --location rotorua
python3 scripts/cli.py search --journal 1767 --json
python3 scripts/cli.py recent --limit 5
```

All the words given must be in the event name. Names change from year to year ("Fieldays 2027",
"Southern Field Days"), so if nothing matches try one distinctive word or `--location`.

## Reading the answer

- Give the event, `event_dates`, `journal` and `publication_date`. The first is the period notified, which
  can be wider than the public opening days. The last is when the notice was published, not when the event was.
- `event_dates` is IPONZ's wording. Formats vary and are not converted.
- `meta.matched` counts all matches and `truncated` says whether `--limit` cut the list (50 for search,
  10 for recent).
- An empty `results` with exit 0 means the whole list was read and nothing matched. Say "not in IPONZ's
  list", not "not notified" and not "not protected". Do not say whether a disclosure at an event affects
  a patent or design. IPONZ's [explanation](https://www.iponz.govt.nz/about-iponz/the-journal/industrial-or-international-exhibition/)
  and a patent attorney are the places for that.
- If `meta.partial` is true, report what `meta.skipped` lists. With `--event-year` this includes entries
  whose year is misprinted, such as "10-11 August 205".

Exit codes: 2 bad request, 4 blocked, 5 IPONZ unreachable, 6 page changed.

## Terms

Crown copyright. Free reproduction is allowed
[for personal or in-house use](https://www.iponz.govt.nz/about-iponz/copyright/) when accurate, current,
not misleading and acknowledged. See [source notes](references/source-notes.md).
Checks: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (one live question).

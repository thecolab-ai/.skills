---
name: nz-public-service-release-calendar
description: "Look up when New Zealand's Public Service Commission plans to publish its next statistics: Public Service staff numbers and contractor spending, Official Information Act (OIA) response rates, the Kiwis Count trust survey, public sector wage movements, and chief executive pay disclosures. Use for \"when are the next public service job numbers out\", \"when do the OIA statistics come out\" or \"next Kiwis Count release date\". Dates are provisional, with no time of day, and only a few months ahead. Not the figures themselves, and not Stats NZ, Treasury, MSD or other agencies' release dates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Public Service Commission Te Kawa Mataaho"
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
  thecolab.source_url: "https://www.publicservice.govt.nz/data/data-releases-calendar"
  thecolab.allowed_domains: "www.publicservice.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Public Service release calendar

When the Public Service Commission plans to publish its next statistics. The calendar covers about six months.

## Commands

```bash
python3 skills/nz-public-service-release-calendar/scripts/cli.py next
python3 skills/nz-public-service-release-calendar/scripts/cli.py next oia --json
python3 skills/nz-public-service-release-calendar/scripts/cli.py next workforce
python3 skills/nz-public-service-release-calendar/scripts/cli.py list "kiwis count" --json
```

- `next [WORDS]` lists releases from today on (New Zealand time), soonest first.
- `list [WORDS]` lists the whole calendar, past dates included.
- Words must all be in the title, or start a word in it. If nothing fits, `no_match` lists every title.
- Both commands take `--json`.

| People ask about | Title to look for |
|---|---|
| public service jobs, staff numbers, consultants | Workforce data |
| trust in government | Kiwis Count Trust survey |
| Official Information Act response rates | OIA statistics |
| public sector pay rises | Labour Cost Index |
| chief executive pay | Remuneration disclosure |

## Answering

- **Every date is provisional.** Say so, and give no time of day: the Commission publishes none.
- **Say what period the figures will cover**, not only when they come out. The March 2027 workforce release covers the December quarter. The OIA release covers six months to December.
- `date` is null when the page gives no exact day or the day conflicts with the weekday or calendar heading. Quote `date_as_printed`.
- Do not guess dates past the end of the calendar (`calendar_ends`). `none_to_come` means it has not been extended.
- `page_updated` is when the Commission last changed the calendar.
- For the figures use `nz-public-service-workforce`, `oia-statistics-nz` or `nz-kiwis-count`.

## Terms

[CC BY 4.0](https://www.publicservice.govt.nz/terms-and-conditions-copyright). Credit the Public Service Commission Te Kawa
Mataaho.

## Resources

- `scripts/cli.py`, `scripts/skillbase.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md`: page layout and checks

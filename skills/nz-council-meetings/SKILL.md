---
name: nz-council-meetings
description: "Find New Zealand council meetings, agendas and minutes across 19 city, district and regional councils: what is coming up, what was cancelled or postponed, links to the papers, and keyword search of agenda item titles. Use for questions such as what is on a council's next agenda, which councils are discussing water or rates, or where a meeting's minutes are. Reads councils on the InfoCouncil platform, including Christchurch, Dunedin, Tauranga, Hutt City, Hastings and Northland. Does not cover Auckland, Wellington or Hamilton, read PDF text, or summarise decisions. Not for council events or pools, or for central-government consultations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland,waikato,bay-of-plenty,hawkes-bay,manawatu-whanganui,wellington,canterbury,otago,southland"
  thecolab.category: "government"
  thecolab.source_owner: "Participating New Zealand councils"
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
  thecolab.source_url: "https://hastings.infocouncil.biz/"
  thecolab.allowed_domains: "aucklandcouncil.resolve.red,carterton.infocouncil.biz,centralotago.infocouncil.biz,christchurch.infocouncil.biz,councillive.ccc.govt.nz,hastings.infocouncil.biz,horowhenua.infocouncil.biz,huttcity.infocouncil.biz,infocouncil.boprc.govt.nz,infocouncil.dunedin.govt.nz,infocouncil.fndc.govt.nz,infocouncil.tauranga.govt.nz,napier.infocouncil.biz,northland.infocouncil.biz,palmerstonnorth.infocouncil.biz,southland.infocouncil.biz,tararua.infocouncil.biz,taupo.infocouncil.biz,waimate.infocouncil.biz,wairoa.infocouncil.biz,westernbayofplenty.infocouncil.biz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Council Meetings

Read-only lookup of council meetings and their papers from the public InfoCouncil sites that 19 councils use.

## Commands

```bash
# Next meetings listed for one council
python3 scripts/cli.py meetings --council hastings --from 2026-12-22 --json
# Past meetings of one committee, with links to agendas and minutes
python3 scripts/cli.py meetings --council northland --committee "transport" --from 2026-10-01 --to 2026-12-31 --json
# Every covered council, last 30 days onwards
python3 scripts/cli.py meetings --json
# Agenda items whose title contains every word
python3 scripts/cli.py search "long term plan" --council napier --council dunedin --from 2026-11-01 --json
# Each council's platform, what works and its newest meeting
python3 scripts/cli.py coverage --json
```

- `--council` takes a short or full name and repeats. Without it, all councils are read one after another, which takes one to two minutes.
- Dates are New Zealand dates. The default is 30 days ago onwards, and a range can touch three calendar years at most.
- `--committee` matches part of the meeting name and ignores macrons. "Council" also matches "Council Workshop".
- `meetings` returns up to 100 entries (`--limit`). `search` opens up to 20 agendas (`--max-agendas`, up to 60), newest first, or soonest first when `--from` is today or later.

## Reading the answer

- **Check `meta.complete`, `meta.failed` and `meta.warnings` before saying nothing was found.** Name the councils in `meta.checked`, and any in `meta.failed`.
- **A gap is not a cancellation.** Councils list a meeting only once its papers are out, usually a few working days ahead. Most do not meet over December and January. For dates further ahead, send the user to the council's own meeting calendar.
- `status` is `cancelled` or `postponed` only when the council's page says so, with its words in `status_text`. Otherwise it is `upcoming`, `today` or `past`, worked out from the date. `past` does not prove the meeting went ahead.
- `start` carries the NZ offset. It is null when the council gives no clock time (Dunedin, Southland, Waimate and Wairoa never do); use `date` and `time_text`.
- `time_note` holds any other words the council put in the time column, such as the licence application being heard, as published.
- `entry_type` is `supplementary` for late papers to a meeting listed separately, so do not count those as extra meetings. `released_document` is a report Christchurch published later, not a meeting.
- Agendas hold staff recommendations. Only minutes record decisions, and they may be unconfirmed until the next meeting; the document `title` says so where the council does.
- `livestream_page` is the council's general page. Only Christchurch links one here. The platform has no link for each meeting's stream.

## What search covers

Search reads the contents list of agendas published as web pages. It does not read report text, attachments or minutes. Agendas that exist only as PDF are listed in `meta.search.pdf_only_not_searched`: say their text was not searched. In 2026 every agenda from Hutt City, Southland, Tararua, Taupō and Waimate was PDF only, as were nearly all from Wairoa and Tauranga.

## Limits

- Other councils are not covered. Auckland has moved to a different system. `--council` rejects names it does not cover.
- Bay of Plenty Regional Council usually answers only from New Zealand networks. Elsewhere it is reported as failed.
- Far North's newest listed meeting was 22 October 2026 when checked on 22 December. `coverage` marks a council `stale` after 45 quiet days, not counting the summer break.
- A changed page layout is an error (exit 6), never an empty list.
- Official meeting and item titles are returned as published and can name people or businesses. Do not use this skill to look up individuals.

## Terms

The papers belong to each council, and the listing pages state no reuse licence. Check the council's own website terms before republishing. No robots.txt disallows the pages this skill reads (checked 22 December 2026). See `references/source-notes.md` for hosts, page formats and request counts.

## Checks

```bash
python3 scripts/test_contract.py   # offline
python3 scripts/smoke_test.py      # live, small
```

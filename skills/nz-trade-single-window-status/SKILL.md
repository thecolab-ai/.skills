---
name: nz-trade-single-window-status
description: "Check whether New Zealand Customs says Trade Single Window (TSW) is operational, down or having problems, and the outage and planned maintenance times on its status page. Use when import, export, cargo or excise entries will not lodge in TSW, or to ask when TSW maintenance is. Gives Customs' own statement, not a live test of the system. Not for the state of one lodgement or shipment, MPI or broker software outages, or past outages."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "New Zealand Customs Service"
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
  thecolab.source_url: "https://www.customs.govt.nz/business/trade-single-window-tsw/current-tsw-status"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Trade Single Window status

Reads the one page where Customs says whether Trade Single Window (TSW) is working and when
maintenance is planned.

```bash
python3 skills/nz-trade-single-window-status/scripts/cli.py now
python3 skills/nz-trade-single-window-status/scripts/cli.py now --json
```

## Reading the answer

- `statement` is the headline in Customs' words. `text` is everything on the page. Read it all:
  an update can sit under the headline.
- `site_alert` is any alert the Customs site shows above the page. Give it first: it can be newer
  than the headline. It is null when there is none.
- `times` are the maintenance and outage rows. Give the words as printed, such as "Every Sunday
  from 2am to 4am". The page does not name a time zone; it is a New Zealand service.
- Customs does not date the statement. Say "Customs' page showed this at" with
  `meta.retrieved_at_nz`. `meta.latest_data` is when the page last changed, which can be months ago.
- "Operational" is Customs' statement, not a live test. If someone cannot lodge, say so and
  send them to Customs or their software provider. Do not tell them the fault is theirs.
- Do not work out whether a lodgement will be on time or accepted.
- `meta.partial` means the page changed shape. Use `text`.

There is no history: only what the page shows now. For Customs announcements use
`nz-customs-notices`.

See `references/source-notes.md` for the page layout.

## Terms

Customs publishes this under the [Creative Commons Attribution 4.0 licence](https://creativecommons.org/licenses/by/4.0/):
[copyright](https://www.customs.govt.nz/about-us/about-this-website/copyright) and
[terms of use](https://www.customs.govt.nz/about-us/about-this-website/terms-of-use).
Keep this attribution: "This work is based on/includes New Zealand Customs data which is
licensed by New Zealand Customs Service for re-use under the Creative Commons Attribution
4.0 International licence." Logos and third-party material are not covered. Customs says
the site is general information, not legal advice, and may change without notice.

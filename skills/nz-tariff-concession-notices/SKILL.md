---
name: nz-tariff-concession-notices
description: "New Zealand Customs tariff concession notices: importers' applications open for objection, and concessions approved, declined, modified or withdrawn. Search recent notices by goods, tariff item, applicant or concession reference, and read one notice's schedule with duty rates, dates and the objection closing date. Use when a manufacturer or importer asks whether anyone has applied for a concession on goods like theirs. Not the full list of concessions in force, tariff classification, duty rates in general or advice on objecting."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "New Zealand Customs Service"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.customs.govt.nz/business/tariffs/tariff-concession-notices"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Customs tariff concession notices

A tariff concession lets named goods in at a lower duty, usually free, where no suitable New
Zealand alternative is made. Customs advertises each application for objection, then publishes
what it approved, declined, changed or withdrew. The notices are PDFs. This reads their tables.

```bash
python3 skills/nz-tariff-concession-notices/scripts/cli.py list --limit 6
python3 skills/nz-tariff-concession-notices/scripts/cli.py list --kind approval --year 2025 --json
python3 skills/nz-tariff-concession-notices/scripts/cli.py search "fish oil" --notices 10
python3 skills/nz-tariff-concession-notices/scripts/cli.py search --item 8479.89 --kind advertisement --year 2026 --json
python3 skills/nz-tariff-concession-notices/scripts/cli.py search 312556E
python3 skills/nz-tariff-concession-notices/scripts/cli.py read https://www.customs.govt.nz/media/ghgndgag/tariff-concession-advertisement-notice-34-2026.pdf --json
```

1. `list` gives the notices, latest number first. `--kind` is `advertisement` (open to
   objection until its closing date) or `approval` (decisions of every sort).
2. `search` opens the latest notices one by one and looks in their tables for goods, an
   applicant or a reference. Every word must start a word there. `--item` finds a tariff item or
   heading. It opens 12 notices unless `--notices` says otherwise (up to 40), and each takes two
   or three seconds. Narrow with `--kind` and `--year` before asking for more.
3. `read` gives every row of one notice, by the address the others print.

To follow one application, search its reference: the advertisement and the later decision
carry the same one.

## Reading the answer

- `decision` is the heading the row sits under: advertised for objection, approved, approved
  subject to prescribed purposes and conditions, declined, or withdrawn. An advertised row is an
  application, not a concession.
- `objections_close` and `dated` are printed in the notice. `published` is only when Customs put
  the document on its site; notices from before 2023 mostly say 22 December 2022.
- Advertisement 34 of 2026 prints a closing date before its own date. `meta.notes` flags this.
  Give both dates and send the person to Customs. Do not correct it yourself.
- `effective_from` and `effective_to` are month/year as printed, such as `11/26`. Null means the
  notice prints two dots there, or has no such column.
- `duty_normal` and `duty_preferential` are the rates as printed, usually `Free`.
- `tariff_items` can be broad (`8479.89`, `Chapter 39`, `Section VI`). `--item` matches a broad
  item to a full one in either direction, but not whole sections. So `Chapter 84` turns up for
  any 84 item: read the goods.
- Withdrawals and unused concessions print only the first and last words of the goods, such as
  "Vacuum…foodstuffs". Search by tariff item or reference for those.
- `category_meaning` is Customs' own key, for example "Inputs to Manufacturing – Inability to
  Supply".

## Limits

- `meta.not_searched` counts notices that fit but were not opened. "No match" covers only the
  notices opened, never all concessions. Check the notes for the range attempted and any unread notices.
- A scanned or damaged notice is linked in the notes and `meta.partial` is true. Give its link.
  If no selected schedule can be read, the search returns an error.
- This is not the list of concessions in force. Many predate these notices. Customs' Working
  Tariff Document holds that, and `customs-tariff-nz` covers tariff items and rates.
- Do not say whether goods qualify, or whether or how to object. The notice sets out how to
  object and Customs decides.
- Applicants' addresses and officials' names are left out. The document has them.

See `references/source-notes.md` for the layouts.

## Terms

Customs publishes this under the [Creative Commons Attribution 4.0 licence](https://creativecommons.org/licenses/by/4.0/):
[copyright](https://www.customs.govt.nz/about-us/about-this-website/copyright) and
[terms of use](https://www.customs.govt.nz/about-us/about-this-website/terms-of-use).
Keep this attribution: "This work is based on/includes New Zealand Customs data which is
licensed by New Zealand Customs Service for re-use under the Creative Commons Attribution
4.0 International licence." Logos and third-party material are not covered. Customs says
the site is general information, not legal advice, and may change without notice.

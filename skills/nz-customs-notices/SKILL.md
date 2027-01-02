---
name: nz-customs-notices
description: "Search New Zealand Customs news: important notices (border rule, levy, duty and form changes for importers, exporters, brokers and travellers, back to 2016) and media releases such as drug, cocaine, meth, tobacco and cash seizures at the Port of Tauranga, Auckland Airport and elsewhere. Lists by words and date and shows the full text of one item. Not for total seizure statistics, court records, Trade Single Window outages, tariff concession notices or other agencies' news."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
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
  thecolab.source_url: "https://www.customs.govt.nz/about-us/news/important-notices"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Customs notices, media releases and announced seizures

Two channels: important notices (what changes for people dealing with Customs) and media
releases (including announced seizures).

```bash
python3 skills/nz-customs-notices/scripts/cli.py notices --limit 10
python3 skills/nz-customs-notices/scripts/cli.py notices levy --since 2026-06-01 --json
python3 skills/nz-customs-notices/scripts/cli.py notices tobacco --year 2025
python3 skills/nz-customs-notices/scripts/cli.py media tauranga cocaine --json
python3 skills/nz-customs-notices/scripts/cli.py media seiz --since 2026-10-01 --until 2026-12-31
python3 skills/nz-customs-notices/scripts/cli.py read https://www.customs.govt.nz/about-us/news/media-releases/customs-seizes-100-kilograms-of-cocaine-in-tauranga
```

- Words are looked for in titles and summaries only, not the full text. Every word must
  start a word there, so `seiz` finds seizes, seized and seizure. Try a second word before
  saying there is nothing.
- `notices` covers the current page, which Customs restarts each year. `--year` reads that
  year's archive (2016 on). Early in January the previous year can still be on the current page.
- `--since` and `--until` are publication dates (YYYY-MM-DD). They do not work with
  `--year`, because the archive lists give only the year.
- `--limit` is 25 by default, newest first. `meta.total` counts every match.
- `read` takes the address of one item from a list and gives its whole published text.

## Reading the answer

- `published` is the publication date. When a rule starts, or when a seizure happened, is in
  the text. Read the item before giving either date.
- Media releases dated 5 February 2020 are older ones that Customs loaded that day. Their
  real date is not published there. Do not present it as when the seizure was announced.
- Keep Customs' words for amounts: "nearly", "an estimated", "street value".
- Media releases are the cases Customs chose to announce. Several can concern one
  investigation. Do not add amounts up or present them as totals for a port or a year.
- Releases can name people. Leave out names, ages and home towns of people arrested or
  sentenced unless the user asks about that published case.
- If `meta.partial` is true, some notices could not be checked. Otherwise, no match means no title or summary matched the filters. It does not show there was no seizure or change.
- For Trade Single Window outages use `nz-trade-single-window-status`.

See `references/source-notes.md` for the list interface.

## Terms

Customs publishes this under the [Creative Commons Attribution 4.0 licence](https://creativecommons.org/licenses/by/4.0/):
[copyright](https://www.customs.govt.nz/about-us/about-this-website/copyright) and
[terms of use](https://www.customs.govt.nz/about-us/about-this-website/terms-of-use).
Keep this attribution: "This work is based on/includes New Zealand Customs data which is
licensed by New Zealand Customs Service for re-use under the Creative Commons Attribution
4.0 International licence." Logos and third-party material are not covered. Customs says
the site is general information, not legal advice, and may change without notice.

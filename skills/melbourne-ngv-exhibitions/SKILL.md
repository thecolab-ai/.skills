---
name: melbourne-ngv-exhibitions
description: "Look up current and upcoming National Gallery of Victoria exhibitions in Melbourne, Australia and NGV touring listings. Find exhibition dates and free or ticketed labels by venue, title, period or admission for personal study or research. Excludes events, ticket availability and the archive."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "National Gallery of Victoria"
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
  thecolab.source_url: "https://www.ngv.vic.gov.au/whats-on/exhibitions/"
  thecolab.allowed_domains: "www.ngv.vic.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# National Gallery of Victoria exhibitions

Read current and upcoming NGV exhibition listings for personal study or research.
Use `--venue` with International, Australia (The Ian Potter Centre) or Touring.
Full venue labels such as `NGV International` and `Ian Potter Centre` work.
`--search` matches title or subtitle text, ignoring case, accents, quotes and
dash style. Combine `--period Current` or `--period Upcoming` with
`--admission free` or `--admission ticketed` to filter by the printed labels.
An admission filter excludes exhibitions without an admission label.

```bash
python3 skills/melbourne-ngv-exhibitions/scripts/cli.py --json
python3 skills/melbourne-ngv-exhibitions/scripts/cli.py --venue International
python3 skills/melbourne-ngv-exhibitions/scripts/cli.py --venue Australia --search "Top Arts" --json
```

- Quote the gallery's period label, venue, dates and admission wording. Keep
  the detail link. A missing admission label means unknown. Ticketed does
  not establish price or availability.
- `end_month` without `end_date` means the exact day is unknown. Ongoing
  displays have no fixed dates here. Exhibition runs do not establish opening
  days or times. Melbourne dates use AEST or AEDT. A tour may span multiple
  venues and time zones.
- `total` covers the whole grid before filters. If `partial` is true, give
  `skipped_count` and the titles or card positions in `skipped`. A filter
  with no verified matches on a partial grid returns an error.
- `latest_data` is null because the listing has no update date. Use UTC
  retrieval time. See [source notes](references/source-notes.md).

## Restricted use

Credit the [National Gallery of Victoria](https://www.ngv.vic.gov.au/whats-on/exhibitions/).
Its [copyright notice](https://www.ngv.vic.gov.au/about/reports-and-documents/copyright-and-reproductions/)
allows personal study or research and certain non-commercial educational
use by Australian teachers, subject to conditions including no alteration
or repurposing. Check permissions for other uses, including commercial reuse.
The fixture uses invented titles with representative listing fields.
No artwork, images or exhibition descriptions are bundled.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for fixtures
and a live lookup. `scripts/provenance.py` formats results.

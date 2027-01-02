---
name: nz-excise-due-dates
description: "Look up when New Zealand Customs says an excise entry (excise return) and excise payment are due for a month goods were removed: brewery, winery, distillery, fuel and tobacco licensees, on monthly, six-monthly or annual cycles. Gives the published due dates, flags dates that Customs has printed wrongly, and shows the published rules on cycles, nil returns and late penalties. Not for excise rates or amounts, GST or income tax due dates, or import entry deadlines."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "business"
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
  thecolab.source_url: "https://www.customs.govt.nz/business/excise/entry-lodgement-timing"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ excise entry and payment due dates

Reads the due date calendars on Customs' "Entry lodgement timing" page.

```bash
python3 skills/nz-excise-due-dates/scripts/cli.py dates --removed 2026-12 --cycle monthly
python3 skills/nz-excise-due-dates/scripts/cli.py dates --removed 2026-12 --product alcohol --json
python3 skills/nz-excise-due-dates/scripts/cli.py dates --cycle annual
python3 skills/nz-excise-due-dates/scripts/cli.py rules
```

- `--removed YYYY-MM` is the month the goods were removed, not the month the entry is due.
- `--cycle` is `monthly`, `six-monthly` or `annual`. Customs publishes the two longer cycles
  for alcohol only.
- `--product` is `alcohol`, `fuel` or `tobacco`. Fuel and tobacco have one payment date and
  alcohol another.
- `rules` gives the page's text on cycles, nil returns, thresholds and late penalties.

## Reading the answer

- The entry due date and the payment due date are separate. Give both and name each.
- Each date comes as printed (`entry_due`) and as `entry_due_date` (YYYY-MM-DD). Payment
  dates follow the same pattern.
- `problems` lists dates that cannot be right as printed, such as an entry due before the
  goods were removed. The `_date` field is then null. Give the printed date with the problem and suggest checking with
  Customs. Do not correct the date or work out another one.
- If a cycle's calendar does not cover the month, `meta.notes` gives the period it covers.
  Say the date is not published there. Do not calculate it from the working day rule.
- `latest_data` is the later of the page's own update line and the site's change date.

Which cycle a licensee is on is their own arrangement with Customs. See
`references/source-notes.md` for the tables.

## Terms

Customs publishes this under the [Creative Commons Attribution 4.0 licence](https://creativecommons.org/licenses/by/4.0/):
[copyright](https://www.customs.govt.nz/about-us/about-this-website/copyright) and
[terms of use](https://www.customs.govt.nz/about-us/about-this-website/terms-of-use).
Keep this attribution: "This work is based on/includes New Zealand Customs data which is
licensed by New Zealand Customs Service for re-use under the Creative Commons Attribution
4.0 International licence." Logos and third-party material are not covered. Customs says
the site is general information, not legal advice, and may change without notice.

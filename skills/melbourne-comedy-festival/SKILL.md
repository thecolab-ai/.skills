---
name: melbourne-comedy-festival
description: "Find Melbourne International Comedy Festival gift voucher shows in Australia by act, title or session date. Check listed times, venues and prices for a selected show. Excludes the wider festival, voucher balances and live ticket availability."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Melbourne time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Melbourne International Comedy Festival"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://www.comedyfestival.com.au/all-the-shows-to-choose-from/"
  thecolab.allowed_domains: "www.comedyfestival.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne International Comedy Festival gift voucher shows

Use the [festival gift voucher directory](https://www.comedyfestival.com.au/all-the-shows-to-choose-from/)
for shows and sessions listed for festival vouchers. This excludes purchases
through external ticket sellers. The festival may add more shows. A missing
show may still appear in the wider festival.

Run in this directory. Without filters the CLI lists the whole voucher
directory. Combine a case-insensitive title or performer substring with
a Melbourne date. Copy a returned `show` slug for details.

```sh
python3 scripts/cli.py --search 'Story Soup' --date 2027-04-10
python3 scripts/cli.py --show absolute-dark-comedy --json
```

- Report local start times including the Melbourne UTC offset. A passed
  date is flagged. The current date flag says nothing about whether a
  session has started. `latest_data` is the published festival year.
- Only `--show` checks the linked show page. Retain any cancellation
  or sold-out flags with the session label. Even an on-sale label cannot
  confirm availability. Report the **whole show's** AUD ticket prices,
  conditions and venue schedule separately from the filtered sessions.
  Match dates and times to venues using that schedule. One show can use
  several rooms and the listed price range can include discounts.
  The venue panel and timetable may label rooms differently. Keep both.
- Cite the directory, show URL and UTC retrieval time. JSON includes
  totals, returned and skipped counts for shows and sessions, skipped
  identifiers, partial coverage and paging completion. No match or bad input
  exits 2, no match with skipped entries 6, missing time zone data 3, access or
  network errors 4 or 5 and an unverifiable source 6. A directory with no shows
  also exits 6, because the site prints no notice that would confirm it. No purchase or redemption functions.

© Melbourne International Comedy Festival. The [linked terms](https://www.comedyfestival.com.au/privacy-policy/)
include ticket conditions and a rights reservation for MICF and licensors
in the social media policy. No open licence or commercial reuse grant
was identified for listings. MIT covers the code.
See [source notes](references/source-notes.md).

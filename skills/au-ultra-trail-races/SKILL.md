---
name: au-ultra-trail-races
description: "Look up Australian ultra and trail running races in AUTRA’s 2026 and 2027 calendars by year, month, state or name. Get start dates, distances or durations, venues and event links. No entries, live cancellations or results."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Australian Ultra & Trail Runners Association"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.autra.asn.au/upcoming-2027"
  thecolab.allowed_domains: "www.autra.asn.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian ultra and trail races

Read one AUTRA calendar from this directory. Choose [2026](https://www.autra.asn.au/upcoming-2026)
or [2027](https://www.autra.asn.au/upcoming-2027). All commands accept `--json`.

    python3 scripts/cli.py 2027 --state WA --month 1
    python3 scripts/cli.py 2027 --name "2 Rivers" --json
    python3 scripts/cli.py 2026 --name "Adelaide 24" --json

Omit filters for the full annual table. Combine a start month (1–12), a
case-insensitive name fragment and a state or territory code (ACT, NSW,
NT, QLD, SA, TAS, VIC or WA). Search matches the **start** of a multi-day
race. It cannot confirm sessions on later days.

- Keep the entire name and any cancellation or postponement wording.
  These are listings. They include past and cancelled races. Listing
  does not establish that a race ran or will run.
- Report `printed_date` alongside `start_date` if `year_from_calendar`
  is true. Start times and time zones are absent. A true
  `start_before_wa_today` means the start date has passed even in
  Western Australia (UTC+08). False does not mean upcoming.
- Quote `distances_or_durations` verbatim, including units, team
  options, race formats and tentative wording. Never assume kilometres
  for a bare number. Missing venues or event links are unknown.
- Quote `member_discount_label` as printed in the public AUTRA member
  discount column. Blank means unknown. Keep conditions and never add
  a currency or percent sign to a bare number.
- Include the annual URL, UTC retrieval time, `returned` and `total`.
  The calendar gives no update date. `paging_complete` covers the one
  published table only. If `partial`, give row warnings and report
  `skipped_count` and named omissions in `skipped`.

Exit 2 means invalid input or no match, 4 blocked or rate limited, 5
network failure and 6 changed or unverifiable data.

AUTRA's calendar states © Australian Ultra & Trail Runners Association,
all rights reserved. No open licence identified. The [event listing
policy](https://www.autra.asn.au/event-listing-policy) describes listing
requirements. AUTRA says it cannot verify that events meet them.
No safety assessment, entries, discount codes, eligibility, results or live status.
See [source notes](references/source-notes.md).

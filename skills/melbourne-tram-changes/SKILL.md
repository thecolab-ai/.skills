---
name: melbourne-tram-changes
description: "Read Melbourne, Australia planned tram disruptions from the Yarra Trams calendar by route, date, area or event, including network-wide notices, times and published changes. No live running status or journey planning."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "transport"
  thecolab.source_owner: "Yarra Trams"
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
  thecolab.source_url: "https://yarratrams.com.au/planned-disruptions"
  thecolab.allowed_domains: "yarratrams.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne tram service changes

Read [Yarra Trams’ planned disruptions calendar](https://yarratrams.com.au/planned-disruptions)
from the skill folder. Requires Python 3.10+, network access and system time
zone data for Australia/Melbourne.

```bash
python3 scripts/cli.py --route 86
python3 scripts/cli.py --route 70 --on 2027-01-26 --json
python3 scripts/cli.py --search "St Kilda" --json
python3 scripts/cli.py --json
```

- Supply an exact route number (also accepts “Route 86” or “tram 86”) to
  include that route and **All Trams** notices. Omit filters for all rows.
  A missing notice or empty match cannot establish normal service.
- Use `--on YYYY-MM-DD` for inclusive date spans, including those starting
  in an earlier month. A span can contain days without changes.
  Use `--search` for a substring of the event, area or further information.
  Matching ignores case, accents, quotes and dash styles. Filters combine.
  Omit text filters to include network notices that lack the search words.
- Quote the date range, time wording, routes, area and source link. Use
  Melbourne local time (AEST or AEDT with daylight saving). Null means
  unpublished. Use the calendar link when no detail link is given.
  A date range may contain multiple short changes.
- Check individual dates against the requested day. The calendar can include
  past events. Report skipped rows and months with no verifiable rows
  when `meta.partial` is true. Flag a stale
  calendar if `all_dates_past` is true. This source gives no live tram status.
  See [source notes](references/source-notes.md).

[Terms and conditions](https://yarratrams.com.au/terms-conditions) reserve rights
to © Yarra Journey Makers Pty Ltd trading as Yarra Trams. Personal
non-commercial use only. Retain the copyright notice, do not charge or
redistribute, and obtain consent for other uses unless permitted by law.
Give facts and links.

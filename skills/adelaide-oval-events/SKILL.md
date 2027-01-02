---
name: adelaide-oval-events
description: "Find matches, concerts and other events at Adelaide Oval in South Australia by local date, title, team or venue category. Returns published date spans, first start times and event links. No ticket availability, bookings or live scores."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.place: "adelaide"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Adelaide Oval SMA Ltd"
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
  thecolab.source_url: "https://www.adelaideoval.com.au/whats-on/"
  thecolab.allowed_domains: "www.adelaideoval.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Adelaide Oval events

Read the venue’s [What’s On calendar](https://www.adelaideoval.com.au/whats-on/) with Python 3.10+, network access and Australia/Adelaide time zone data.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --date 2027-04-10
python3 scripts/cli.py --date 2027-02-10 --json
python3 scripts/cli.py --find Strikers --json
python3 scripts/cli.py --find cricket --json
```

- Omit filters for the full listing. Combine an Adelaide calendar date with a case-insensitive title substring or exact category such as `cricket` or `stadium club`. The search accepts “vs”, “vs.” and “versus” for “v”. The venue’s `event_types` can overlap or be empty. Dates in the examples are seasonal. Use the current listing to find available dates.
- Preserve the title, event link, local offset and inclusive date range. Adelaide uses ACST or ACDT. For multi-day events, `first_start` is the start on day one. A date within the span does not confirm play, a particular session or a daily start time.
- When `meta.skipped_count` is positive, name the skipped events from `meta.skipped`. The reported date bounds cover readable cards only. An unsuccessful filter with unreadable cards exits 6.
- Quote the UTC retrieval time. The calendar has no reliable update date. It can include events that have started or finished. Check the linked event for changes. No match means no listing found, with coverage beyond the published events unknown.

[Adelaide Oval SMA Ltd terms](https://www.adelaideoval.com.au/terms-conditions/) limit the website to information purposes, disclaim reliance and give no assurance of accuracy or completeness. Content can change without notice. No open licence identified. See [source notes](references/source-notes.md).

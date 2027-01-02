---
name: nz-arts-funding
description: "Look up Creative New Zealand’s arts funding calendar by fund name. Read application and expression of interest dates, closing dates and expected results for listed rounds. No eligibility checks, awards or applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Creative New Zealand"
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
  thecolab.source_url: "https://creativenz.govt.nz/funding-and-support/all-opportunities/funding-calendar"
  thecolab.allowed_domains: "creativenz.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Creative New Zealand funding calendar

Read the [open and upcoming funding rounds](https://creativenz.govt.nz/funding-and-support/all-opportunities/funding-calendar) for arts funds, scholarships and residencies. All examples use the public calendar only.

```sh
python3 skills/nz-arts-funding/scripts/cli.py --json
python3 skills/nz-arts-funding/scripts/cli.py --fund "International Engagement"
python3 skills/nz-arts-funding/scripts/cli.py --fund "Arts Organisations" --json
```

- `--fund` matches part of a fund name, ignoring case. Omit it for all rounds in this section. Counts refer to rounds, including separate rounds under a single fund. The calendar has no further pages.
- Preserve the opening type, results label, asterisks and fund notes. Use `meta.calendar_notes` for notices applying to the whole calendar. Expressions of interest and applications can have different dates. Keep approximate dates as published.
- Check `meta.site_notices` for separate publisher alerts such as holiday closures or portal outages. Attribute them to Creative NZ. An empty list does not confirm that the portal is available.
- If `meta.partial` is true, report `skipped_count` and `skipped`. These rounds are included in the total. An unmatched search on a partial calendar exits 6.
- Dates are New Zealand calendar days (Pacific/Auckland). The calendar omits clock times. A fund may close earlier than the end of the day. Check the linked fund details for cutoffs and qualifications.
- `closing_date_passed` only compares the listed closing date with the NZ retrieval day. Neither a false flag nor the calendar section confirms that applications are open. Quote notes as the publisher's statements. The calendar may change as rounds are confirmed.
- `latest_data` is the published calendar year. Update date unknown. `retrieved_at` is UTC. Missing round names and fund links are null. No eligibility assessment, closed-round history or application submission.

The calendar footer credits Creative NZ, copyright 2021. Its [general copyright statement](https://creativenz.govt.nz/copyright) returned a page-not-found notice at verification. Reuse and commercial permissions are unknown. See [source notes](references/source-notes.md).

An empty, missing or unreadable section exits 6.

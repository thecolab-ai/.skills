---
name: nz-cruise-schedule
description: "Look up New Zealand Cruise Association 2026–27 scheduled port calls by ship, port, arrival, departure or date during a visit nationwide. Includes cancelled and added listings, printed times and guest and crew fields. No live movements, actual passenger counts or berth confirmation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "New Zealand Cruise Association"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://newzealandcruiseassociation.com/schedules/"
  thecolab.allowed_domains: "newzealandcruiseassociation.com,docs.google.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ cruise schedule

From this directory, query the [NZ Cruise Association schedule](https://newzealandcruiseassociation.com/schedules/).

```bash
python3 scripts/cli.py --arrival 2026-12-24
python3 scripts/cli.py --port Dunedin --on 2026-12-28
python3 scripts/cli.py --port Auckland --ship Carnival --json
```

Omit filters for the full published 2026–27 sheet, including earlier listings.
Ship and port filters match substrings of the original labels without regard to case.
Use `--arrival YYYY-MM-DD` or `--departure YYYY-MM-DD` for those date columns.
Use `--on YYYY-MM-DD` for any day from arrival through departure inclusive.
All filters combine and include annotated rows, even cancellations. A date
match can include an overnight marker instead of a time. All calls support `--json`.

- Quote the original ship and port labels, including cancellations and additions.
  `annotations` repeats those words from either label. An empty list does not confirm a sailing.
  Carry through any partial flag and skipped rows, even for filtered queries.
  Counts are sheet rows. A single visit can span multiple rows.
- Include both dates with the times. Leave `o/n` as printed and nulls unknown.
  NZCA gives no timezone on the sheet. Guest and crew fields are schedule
  figures only. No actual passenger counts, berths or live ship positions.
- Retain the warning. NZCA expects changes and says timings are indicative.
  Actual arrival and departure times require the relevant port's own schedule.
- Include the schedule page, public sheet URL and UTC retrieval time.
  `latest_data` is the published season. No last edit date is supplied.

© New Zealand Cruise Association. No open licence identified.
[Membership terms](https://newzealandcruiseassociation.com/terms-and-conditions/)
restrict use and redistribution of member material and require written approval
for commercial use beyond permitted internal use. This skill reads only the
public schedule. Check permissions before republishing or commercial use.

See [source notes](references/source-notes.md). JSON uses `scripts/provenance.py`.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

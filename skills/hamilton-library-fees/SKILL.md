---
name: hamilton-library-fees
description: "Look up Hamilton City Libraries fees and loan periods in New Zealand. Check adult and junior borrowing, daily overdue charges, holds, printing, makerspace and meeting room hire or nonresident membership rates. Excludes accounts, payments, bookings and fee calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.place: "hamilton"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Hamilton City Libraries"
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
  thecolab.source_url: "https://hamiltonlibraries.co.nz/about/fees-and-charges"
  thecolab.allowed_domains: "hamiltonlibraries.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hamilton City Libraries fees

Run from the skill folder with Python 3.10+ and network access.

```bash
python3 scripts/cli.py --search DVDs
python3 scripts/cli.py --search "Meeting Rooms" --json
```

Omit the search for both tables. Search matches part of an item or group
name, ignoring case. Include the group with each answer. Adult and junior
loans can differ for the same item. Give the loan period, borrowing charge
and daily overdue fee separately. Keep both room rates and their conditions.
Service rows have null loan fields. Preserve “Free”, “n/a” and “Price on
request” as printed. Separate fee pages and account rules are outside scope.

Quote NZD and cents, [the fee page](https://hamiltonlibraries.co.nz/about/fees-and-charges),
the effective month in Pacific/Auckland time and UTC retrieval time.
The published month must match the current July–June fee year.
Report returned and total rows and any skipped entries. A partial response
can omit matches. Exit 2 means invalid input or no match, 4 blocked or
throttled, 5 network failure and 6 unverifiable data. Charges remain
unknown on error.

© Hamilton City Libraries. No open licence or commercial reuse grant
was found in the [library policies](https://hamiltonlibraries.co.nz/about/library-policies-and-guidelines).
MIT covers code only. See [source notes](references/source-notes.md).

Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
JSON uses `scripts/provenance.py`.

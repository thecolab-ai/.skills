---
name: nz-select-committees
description: "Look up New Zealand select committees: which bills and inquiries are open for public submissions and when they close, what a committee is working on, its reports, and released submissions and evidence. Use for 'have your say' and 'can I still submit on this bill' questions. Read-only: does not make a submission, list committee members, or name submitters or petitioners."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "New Zealand Parliament"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://selectcommittees.parliament.nz/"
  thecolab.allowed_domains: "selectcommittees.parliament.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Select Committees

Look up select committees, open calls for submissions, committee business, reports and released
evidence from Parliament's public JSON feed. Read-only and keyless.

## Commands

```bash
# current committees and their contact addresses
python3 scripts/cli.py committees --json
# everything open for public submissions now
python3 scripts/cli.py open-submissions --json
# open calls that close in the next 30 days
python3 scripts/cli.py closing-soon --days 30 --json
# a committee's business (add --parliament N for an earlier one)
python3 scripts/cli.py business --committee Health --json
# reports presented since a date
python3 scripts/cli.py reports --since 2026-09-01 --json
# one item by id, or items whose title contains the text
python3 scripts/cli.py item "Building Amendment Bill" --json
# released submissions and evidence on one item
python3 scripts/cli.py evidence "Inquiry into banking competition" --json
```

- `--limit N` (1–100, default 50) bounds every command. `business` and `reports` also take `--page N`
  and `--parliament N`. `total` is the full count; `complete: false` means there is more.
- `item` and `evidence` take an `id` exactly as printed, such as `Briefing/GUID`, or a title. Web addresses are refused.
  `item` searches the titles of open calls, business and reports.
- Bad dates, unknown committees and names that match several committees exit 2.

## Coverage and interpretation

- **No closing date.** When no date is set, `closing_date` is null and `closing_date_note` says so.
  Tell the user no date has been set, not that there is no deadline. `item` gives the committee's own wording.
- `closing-soon` lists only calls with a date set, and warns how many open calls have none.
- Closing times are New Zealand time. Check them on the linked page before relying on them.
- **New Parliament.** The first warning gives the current Parliament. When a committee has no business
  in it yet, `business` shows the previous Parliament and says so. Whether older items were
  reinstated is not checked.
- **Committee members are unavailable**: the feed's member lists are empty.
- Names of submitters and petitioners are left out, and searching for them returns nothing. Linked
  documents are published by Parliament and can hold personal information.
- `evidence` matches the item's exact title in its Parliament, and says `PARTIAL` if there are more
  than 1,000 possible matches.

## Reuse terms

Unconfirmed. Parliament's copyright page is behind a bot wall and could not be read on
22 December 2026. Check with Parliament before republishing or using the data commercially.

## Resources

- `scripts/cli.py`: commands; `scripts/select_committees.py`: feed records and name removal
- `scripts/test_contract.py`: offline contract, feed and privacy tests
- `scripts/smoke_test.py`: fixture check and bounded live probe
- `tests/fixtures/feed.json`: trimmed real call, call detail and report
- `references/source-notes.md`: endpoints, filters and traps

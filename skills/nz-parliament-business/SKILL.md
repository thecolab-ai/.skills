---
name: nz-parliament-business
description: "Look up the New Zealand House of Representatives' agenda and what it got through: the Order Paper for a sitting day (bills and motions in order, stage, who is in charge, debate time, sitting hours), the Government's weekly business statement on what is coming up next week, and the daily progress record of what happened at a sitting. Use for 'what is Parliament debating today', 'when is my bill up next', 'what did the House do on Tuesday'. Does not cover speeches (nz-hansard), a bill's history or sponsor (nz-parliament), vote counts (nz-parliament-votes) or select committee meetings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "New Zealand Parliament"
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
  thecolab.source_url: "https://www.parliament.nz/en/pb/order-paper-questions/"
  thecolab.allowed_domains: "www.parliament.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# House business: agenda, next week and what happened

Three official records answer three different questions. Keep them apart in the answer.

| Question | Command | Record |
|---|---|---|
| What is scheduled for a sitting day? | `agenda` | [Order Paper](https://www.parliament.nz/en/pb/order-paper-questions/order-paper) |
| What does the Government plan for next week? | `upcoming` | [Business statement](https://www.parliament.nz/en/pb/order-paper-questions/business-statement/) |
| What did the House actually do? | `progress` | [Daily progress](https://www.parliament.nz/en/pb/daily-progress-in-the-house/) |

```sh
python3 skills/nz-parliament-business/scripts/cli.py agenda --json
python3 skills/nz-parliament-business/scripts/cli.py agenda --date today --json
python3 skills/nz-parliament-business/scripts/cli.py agenda --find "planning" --date 2026-03-03
python3 skills/nz-parliament-business/scripts/cli.py agenda --section members --limit 50 --json
python3 skills/nz-parliament-business/scripts/cli.py upcoming
python3 skills/nz-parliament-business/scripts/cli.py progress --date 2026-09-22 --json
python3 skills/nz-parliament-business/scripts/cli.py sittings --type order-paper --page 2
```

## Dates come first

- Without `--date` the **newest** document is returned, which can be months old in a recess or after an
  election. Read `sitting_date`, `is_today` and `warning`, and give the date. `house_notice` is what
  Parliament's site says about the next meeting.
- For "today", use `--date today`. An empty answer means that nothing is published for that New Zealand
  date. `last_before` and `next_after` are the nearest dates that have a document.
- `upcoming` is spoken on a Thursday, so its "next week" is the week after `date`.

## Reading the answers

- `agenda` returns orders in the printed sequence. The House usually reaches only the first few, so
  "on the Order Paper" does not mean "will be debated today". Never predict what will be reached.
- 20 orders are returned unless `--limit` says otherwise. `total` and `truncated` show whether there are
  more. `--find` searches the whole paper: titles, the person or committee in charge, and bill numbers.
- `available_for_debate: false` marks the "Business not available for debate" list. `symbols` explains
  marks such as † in `stage`. Bills that share an `order` are taken together, with the debate time
  printed on the first one.
- Notices of motion at the back of the paper are not returned. Open `source_url` (PDF) for them.
- `progress` entries starting with "- " are list items under the line before. A sitting that is extended
  past midnight stays in the record of the day it began. Today's record can be unfinished.
- If `partial` is true, `skipped` names lines that could not be read.

For speeches use `nz-hansard`, for a bill's stages `nz-parliament`, for votes `nz-parliament-votes`.

Terms: [CC BY 4.0](https://www.parliament.nz/Copyright). Credit the Office of the Clerk, link to the
[licence](https://creativecommons.org/licenses/by/4.0/), indicate any changes and do not give
a misleading account of proceedings. Method and layout: [source notes](references/source-notes.md).
Checks: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).

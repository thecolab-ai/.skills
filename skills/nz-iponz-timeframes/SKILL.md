---
name: nz-iponz-timeframes
description: "How long IPONZ says it is currently taking to examine a New Zealand trade mark, patent or design application, first examination report waits by patent technology, the filing date its trade mark examiners have reached, and reply times for correspondence, oppositions and hearing decisions. Also plant variety rights and geographical indications. Published estimates only: no status of an individual application, no due dates worked out, no fees and no advice on expediting."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Intellectual Property Office of New Zealand"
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
  thecolab.source_url: "https://www.iponz.govt.nz/support/timeframes/"
  thecolab.allowed_domains: "www.iponz.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# IPONZ examination timeframes

Reads IPONZ's [timeframes page](https://www.iponz.govt.nz/support/timeframes/) live. Run from the skill folder.

```sh
python3 scripts/cli.py show                              # everything on the page
python3 scripts/cli.py show trade-mark --json
python3 scripts/cli.py show patent --find biotech --json
python3 scripts/cli.py show design --find "initial design"
python3 scripts/cli.py show proceedings
```

Also `plant-variety` and `geographical-indication`. `--find` keeps entries with all the words given.

## Reading the answer

- Each entry has IPONZ's own sentence in `text`, the figure in `value` and `unit`, and `counted_from`
  when the page says what starts the clock. Patent waits run from the request for examination, not from
  filing. Keep working days and months as they are.
- For trade marks give two separate facts: the target (`kind: timeframe`) and the `kind: queue` entry,
  the filing date examiners have reached. The queue box names a month without a year. A note appears
  when that month is not the current one in New Zealand.
- `current_as_of` is the date IPONZ puts on an estimate. Correspondence times carry no date, so say so.
- `kind: condition` is a rule about joining the queue, not a waiting time.
- Do not work out when an application will be examined, and do not describe estimates as guarantees.
- If `meta.partial` is true, report what `meta.skipped` lists. An empty `results` with exit 0 means the
  page was read and nothing matched `--find`.

Exit codes: 2 bad request, 4 blocked, 5 IPONZ unreachable, 6 page changed.

## Terms

Crown copyright. IPONZ calls its website a general guide, not legal advice, and allows free reproduction
[for personal or in-house use](https://www.iponz.govt.nz/about-iponz/copyright/) when accurate, current,
not misleading and acknowledged. See [source notes](references/source-notes.md).
Checks: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (one live question).

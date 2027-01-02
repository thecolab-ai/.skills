---
name: nz-enable-equipment-processing
description: "How far Enable New Zealand has got with disability equipment requests: the date its team is up to for Disability Support Services (DSS) priority 1 equipment requests under review, the date it is up to for successful equipment trials going to purchase order, and what it says about Band 1 equipment. Use for \"what date is Enable up to?\" or \"is Enable still working through November wheelchair requests?\". Covers Enable's area, New Zealand south of the Bombay Hills. Not for one person's request, how long a wait will be, housing or vehicle modifications, who qualifies, needs assessment (NASC), hiring equipment, or the area north of the Bombay Hills, which another provider covers."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Enable New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.enable.co.nz/access-support/equipment/get-equipment/disability-support-services-processing-times"
  thecolab.allowed_domains: "www.enable.co.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Enable equipment processing

The processing dates that Enable New Zealand publishes for disability equipment requests, from one
[page on its website](https://www.enable.co.nz/access-support/equipment/get-equipment/disability-support-services-processing-times).

## Command

```bash
python3 skills/nz-enable-equipment-processing/scripts/cli.py times --json
```

It costs one request and gives one record for each queue:

| `queue` | What `up_to_date` means |
|---|---|
| `priority-1-review` | Enable is now reviewing DSS priority 1 equipment requests "as at" this date |
| `successful-trials` | Enable is now sending purchase orders for successful trials received "as at" this date |
| `band-1` | `null`: Enable says Band 1 equipment is automated and processed daily |
| `other` | A dated line that this skill does not know. Read its `text` |

## Reading the answer

- Give both dates and say which queue each belongs to. They can be weeks apart.
- `text` is Enable's own sentence. Quote it when the wording matters.
- `meta.page_statements` has the conditions beside the dates. Pass on that priority 1 orders with several components or
  customisation take longer to review, and that Enable gives no information on requests sent in after the processing date.
- The page says it is updated on Mondays and Thursdays before 9am but does not show when it last was. When `meta.notes` says
  the newest date is old, tell the user the page may be out of date, for example over a holiday.
- `meta.latest_data` is the newest queue date on the page, not the date of the page.
- `meta.coverage` is Enable's statement of the area it serves.

The dates say where the queue is, not when equipment will arrive. Do not work out a waiting time, and do not say what has
happened to one person's request: their equipment assessor or Enable can.

## Source and terms

Each answer has `meta.source_url` and the retrieval time in UTC and New Zealand time.
[Enable New Zealand's terms](https://www.enable.co.nz/about-us/about-this-site/copyright) allow most text to be copied and shared if it is not
changed, not sold, not used to promote anything or to mislead, and keeps its disclaimers. Credit "Enable New Zealand" in full.
Photos, graphics and the logo are not included.

`meta.partial` is true when a queue was missing or its date could not be read, and `meta.skipped` names it. Exit codes: `4`
blocked, `5` source unavailable, `6` source changed. See `references/source-notes.md`. Check with `scripts/smoke_test.py`.

---
name: nz-taic-rail-marine-inquiries
description: "Look up New Zealand train, ferry, ship and boat accident investigations by the Transport Accident Investigation Commission (TAIC): what happened, where, whether the inquiry has finished, report dates, PDFs and findings. Use for \"what derailments has TAIC investigated near Palmerston North\", ferry groundings, level crossing and signal incidents, jet boat or fishing boat accidents, or a number such as RO-2026-105 or MO-2024-205. Does not cover aircraft, road crashes, accidents TAIC did not investigate, Maritime NZ prosecutions, or live train and ferry disruptions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport Accident Investigation Commission"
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
  thecolab.source_url: "https://taic.org.nz/inquiries-recommendations"
  thecolab.allowed_domains: "taic.org.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# TAIC rail and maritime inquiries

```bash
python3 skills/nz-taic-rail-marine-inquiries/scripts/cli.py search derailment Auckland
python3 skills/nz-taic-rail-marine-inquiries/scripts/cli.py search ferry --mode maritime --from 2015-01-01 --limit 30 --json
python3 skills/nz-taic-rail-marine-inquiries/scripts/cli.py search --status in-progress --limit 40
python3 skills/nz-taic-rail-marine-inquiries/scripts/cli.py search --bbox 172,-44,173.5,-43 --from 2015-01-01 --format geojson
python3 skills/nz-taic-rail-marine-inquiries/scripts/cli.py inquiry MO-2024-205
python3 skills/nz-taic-rail-marine-inquiries/scripts/cli.py inquiry MO-2024-205 --section findings --json
```

## "Around my town"

1. Search the town name. Older reports may use an older spelling, such as "Wanganui".
2. Search the area with `--bbox minLon,minLat,maxLon,maxLat`. Points inside the box are kept
   (checked here, not by TAIC). Add `--from` to read less.
3. Combine the two. About one record in six has no map point. `without_map_point` counts them.

Some map points are rough or wrong, so check that the title names the same area.

## Searching

- All words must appear in the title or summary. Use two or three key words, not a sentence.
  TAIC matches whole words, so "derailment" misses "derailed". Try both forms.
- `report_text_only` counts records with the words only inside the report. `--full-text`
  lists them. They often name a place in passing.
- Results run newest event first and stop at `--limit` (10, up to 1000). When
  `more_available` is true, say the list is not complete. Never give `count` as a total then.
- A search with no dates or words can read all 58 register pages, about a minute.

## Reading an answer

- `outcome` answers "has it finished?". Use it instead of `inquiry_status`: TAIC marks dropped
  inquiries "published", and can publish a final report while the status still says in progress.
- An interim report does not end an inquiry. Its date is `interim_report_date`, null when TAIC
  gives none.
- `incident_date` is the day it happened. `record_changed` is when TAIC last edited the
  record, in New Zealand time. `retrieved_at` is UTC.
- `inquiry` gives the first section, usually the executive summary. `headings` lists the
  rest. Use `--section NAME`, or `--section all`.
- For an open inquiry, report the circumstances only. Do not suggest a cause.
- TAIC finds out why things happened. It does not assign blame. Some events were far offshore.
- An empty list means TAIC has no matching inquiry. It does not mean nothing happened.
- Exit codes: 2 bad input or unknown number, 4 blocked, 5 source down, 6 source changed.

Aircraft: `nz-aviation-inquiries`. Whether recommendations were acted on:
`nz-taic-recommendation-progress`.

[CC BY 4.0](https://taic.org.nz/copyright) unless TAIC says otherwise. Credit TAIC and keep
the context. TAIC says its material [must not be used in legal
proceedings](https://taic.org.nz/terms-and-conditions). See [source notes](references/source-notes.md).

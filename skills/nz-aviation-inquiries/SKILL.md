---
name: nz-aviation-inquiries
description: "Look up New Zealand air accident and aircraft incident investigations by the Transport Accident Investigation Commission (TAIC): what happened, whether the investigation has finished, its stage, report dates and PDFs, and findings. Use for \"what happened in the Whanganui runway incident\", \"is the Air New Zealand engine shutdown inquiry done\", helicopter or plane crashes near a place, or an inquiry number such as AO-2024-007. Does not cover rail or ferry accidents, crashes TAIC did not investigate, police or CAA investigations, or live flight information."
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

# TAIC aviation inquiries

```bash
python3 skills/nz-aviation-inquiries/scripts/cli.py search Whanganui runway
python3 skills/nz-aviation-inquiries/scripts/cli.py search --status in-progress --limit 30 --json
python3 skills/nz-aviation-inquiries/scripts/cli.py search helicopter --from 2024-01-01 --to 2024-12-31
python3 skills/nz-aviation-inquiries/scripts/cli.py search --published-from 2026-06-01
python3 skills/nz-aviation-inquiries/scripts/cli.py search --bbox 168,-45.5,169.5,-44.5 --from 2010-01-01 --format geojson
python3 skills/nz-aviation-inquiries/scripts/cli.py inquiry AO-2024-007
python3 skills/nz-aviation-inquiries/scripts/cli.py inquiry AO-2024-007 --section findings --json
```

## Searching

- All words must appear in the title or summary. Use two or three key words, not a sentence.
  TAIC matches whole words, so "drone" misses "drones". Try both forms.
- TAIC's search also reads whole reports, which mention many other places.
  `report_text_only` counts those extra matches and `--full-text` lists them.
- Older reports spell it "Wanganui". Try both spellings of a place.
- Results run newest event first and stop at `--limit` (10, up to 1000). When
  `more_available` is true, say the list is not complete. Never give `count` as a total then.
- `--bbox minLon,minLat,maxLon,maxLat` keeps map points inside the box (checked here, not by
  TAIC). About one record in five has no map point, so also search by place name.
  `without_map_point` counts those met. Points can be approximate.
- A search with no dates or words can read all 36 register pages, about 40 seconds.

## Reading an answer

- `outcome` answers "has it finished?". Use it instead of `inquiry_status`: TAIC marks dropped
  inquiries "published", and can publish a final report while the status still says in progress.
- An interim report does not end an inquiry. Its date is `interim_report_date`.
- `incident_date` is the day it happened. `record_changed` is when TAIC last edited the
  record, in New Zealand time. `retrieved_at` is UTC.
- `inquiry` gives the first section, usually the executive summary. `headings` lists the
  rest. Use `--section NAME`, or `--section all` for the whole page.
- For an open inquiry, report the circumstances only. Do not suggest a cause.
- TAIC finds out why things happened. It does not assign blame.
- An empty list means TAIC has no matching inquiry. It does not mean nothing happened.
- Exit codes: 2 bad input or unknown number, 4 blocked, 5 source down, 6 source changed.

Recommendations in more detail: `nz-aviation-safety-recommendations`.

[CC BY 4.0](https://taic.org.nz/copyright) unless TAIC says otherwise. Credit TAIC and keep
the context. TAIC says its material [must not be used in legal
proceedings](https://taic.org.nz/terms-and-conditions). See [source notes](references/source-notes.md).

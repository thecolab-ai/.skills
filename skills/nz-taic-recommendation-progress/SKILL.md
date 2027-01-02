---
name: nz-taic-recommendation-progress
description: "Find out whether New Zealand agencies have acted on safety recommendations from the Transport Accident Investigation Commission (TAIC): implemented, being implemented, under consideration, rejected or no further action, with the agency's own explanation. Covers the Civil Aviation Authority, Maritime NZ, KiwiRail, NZTA and the transport ministry in the yearly reports to 30 June, 2022 onward. Use for \"has the CAA done what TAIC recommended\", \"which TAIC rail recommendations are still open\", or a number such as 029/23. Does not cover other recipients such as Airbus, or independent checks of what was done."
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
  thecolab.source_url: "https://taic.org.nz/publications?field_publication_type=383"
  thecolab.allowed_domains: "taic.org.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# TAIC recommendation progress

```bash
python3 skills/nz-taic-recommendation-progress/scripts/cli.py recommendation 029/23
python3 skills/nz-taic-recommendation-progress/scripts/cli.py status --agency caa
python3 skills/nz-taic-recommendation-progress/scripts/cli.py status --recipient KiwiRail --status under-consideration --json
python3 skills/nz-taic-recommendation-progress/scripts/cli.py status --agency mnz --year 2025
python3 skills/nz-taic-recommendation-progress/scripts/cli.py status --inquiry RO-2023-104
python3 skills/nz-taic-recommendation-progress/scripts/cli.py reports
```

- These are the agencies' own answers. TAIC collates them and does not check them. Say "the
  CAA reports it as implemented", not "the CAA has implemented it".
- Each status holds at `period_end`, 30 June of the report year. Give that date. Nothing newer
  is in the source.
- `status` is the printed wording, and `previous_status` is what the report gives for the year
  before. In the reports, "No further action" means implemented in part, with no more to come.
- Joint recommendations have one row per agency, and the answers can differ. Two statuses
  joined by " / " belong to the joint recipients in the order printed.
- `status_in_response` appears when the report's text and its table disagree. Give both.
- An empty `status` means the report leaves it blank. Do not fill it in.
- `response` is the agency's explanation, `recommendation` the wording. Null means the report
  gives none under that number. In the 2022 and 2023 rail sections the answers are grouped by
  topic, so read the PDF for them.
- Implemented and rejected items drop out of later reports. One missing from the newest report
  has not necessarily been implemented: `recommendation NUMBER` finds its last answer.
- An empty list for a number does not show it was ignored. It may have gone to another body.
- Read `warnings`. They say when the report's own total and its table disagree.
- `--agency` is the report section: `caa`, `mnz`, `rail` or `ministry`. `--status accepted`
  also finds "Partially accepted".
- `recommendation` reads up to five PDFs and takes about 30 seconds.
- Reports from 2017 to 2021 give totals and charts only. `reports` links to them.
- Exit codes: 2 bad input or a year without statuses, 4 blocked, 5 source down, 6 source changed.

Recommendations issued, including to manufacturers: `nz-aviation-safety-recommendations`.
What happened: `nz-aviation-inquiries`, `nz-taic-rail-marine-inquiries`.

[CC BY 4.0](https://taic.org.nz/copyright) unless TAIC says otherwise. Credit TAIC and keep
the context. TAIC says its material [must not be used in legal
proceedings](https://taic.org.nz/terms-and-conditions). See [source notes](references/source-notes.md).

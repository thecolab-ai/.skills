---
name: nz-taic-safety-watchlist
description: "Read the New Zealand Transport Accident Investigation Commission (TAIC) Watchlist: the systemic transport safety problems it is most concerned about, what it says should change, how long each has been listed, and the accident inquiries behind each. The 2026 list covers trains passing stop signals (SPADs), recreational boating, workers in the rail corridor, level crossings, and tracking and locating technology. Use for \"what are TAIC's top safety concerns\" or \"which Watchlist topic cites inquiry RO-2022-102\". Does not cover road safety in general, live hazards, or every TAIC inquiry."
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
  thecolab.source_url: "https://taic.org.nz/watchlist"
  thecolab.allowed_domains: "taic.org.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# TAIC safety Watchlist

```bash
python3 skills/nz-taic-safety-watchlist/scripts/cli.py topics
python3 skills/nz-taic-safety-watchlist/scripts/cli.py topic boating
python3 skills/nz-taic-safety-watchlist/scripts/cli.py inquiries --topic "road-rail" --json
python3 skills/nz-taic-safety-watchlist/scripts/cli.py inquiries RO-2022-102
```

- `latest_data` is the day TAIC published this edition. It makes a new one every two years. Say
  which edition you are quoting. Counts in an article, such as signals passed at danger, are
  from when it was written.
- These are TAIC's views and proposals, not rules in force. Say "TAIC says".
- `topic` takes words from the title and gives the problem, TAIC's solution, the other sections
  and the inquiries cited. `first_listed` says when the concern first appeared, as printed.
- `occurred` is the date of the accident or incident. Null means the title gives none.
- `recommendation_text` is TAIC's line about its recommendations, as printed. Where one line
  covers several numbers, do not match states to numbers by position: at least one line is in a
  different order. Use `nz-taic-recommendation-progress` for the state of a single one.
- `link_label` appears when TAIC's reference names one inquiry and its link another. Say so.
- An inquiry that is not cited may still matter. The Watchlist cites only some.
- `inquiries` without a topic reads all five articles and takes about 15 seconds. If one cannot
  be read, `partial` is true and `skipped` names it.
- Other countries' watchlists, linked from the same page, are left out.
- Exit codes: 2 bad input, 4 blocked, 5 source down, 6 source changed.

The inquiries themselves: `nz-aviation-inquiries` and `nz-taic-rail-marine-inquiries`.

[CC BY 4.0](https://taic.org.nz/copyright) unless TAIC says otherwise. Credit TAIC and keep
the context. TAIC says its material [must not be used in legal
proceedings](https://taic.org.nz/terms-and-conditions). See [source notes](references/source-notes.md).

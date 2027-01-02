---
name: canterbury-environmental-alerts
description: "Read Environment Canterbury’s New Zealand environmental incident notices and river and lake health warnings, including spills, fire updates and cyanobacteria bulletins. No marine coverage or live safety assessment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Environment Canterbury"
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
  thecolab.source_url: "https://www.ecan.govt.nz/your-region/your-environment/complying-with-the-resource-management-act/current-environmental-incidents"
  thecolab.allowed_domains: "www.ecan.govt.nz"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canterbury environmental alerts

Read one [Environment Canterbury incident page](https://www.ecan.govt.nz/your-region/your-environment/complying-with-the-resource-management-act/current-environmental-incidents), [river warning list](https://www.ecan.govt.nz/your-region/your-environment/water/health-warnings/river-warnings) or [lake warning list](https://www.ecan.govt.nz/your-region/your-environment/water/health-warnings/lake-warnings). Coverage excludes marine warnings, individual water tests and emergency feeds.

```bash
python3 scripts/cli.py incidents
python3 scripts/cli.py river --json
python3 scripts/cli.py lake --json
python3 scripts/cli.py lake --find temporary --json
```

Use `--find` with a substring of the title, subtitle or text. Local matching ignores case, macrons and apostrophes. Spaces can stand for slashes or dashes. A literal slash also matches. A search miss says nothing about actual conditions.

Use the full warning heading or the exact word `temporary` or `permanent` to include that entire section. Other text matches retain their own headings. Quote an explicit empty notice only for its section. Look in the group’s `notice` or, for empty results, `meta.note`.

Keep the heading, title, subtitle, text, dates and links together. Pair `link_labels` with `links` in order. Quote any explicit empty notice with its own heading. A lake page can carry both a temporary section with no notices and permanent warnings. Never infer present safety, a lifted warning or a missing year. These are council statements and can be stale.

Cite `meta.source_url` and UTC `retrieved_at`. The council's page edit date in `latest_data` can predate entries. Dates and times in the notices are as printed in the New Zealand context (Pacific/Auckland). The subtitle may instead be a location. Missing subtitles are null. Report the warning naming skipped bulletins or missing subtitles. `total` includes skipped rows and excludes empty-section messages. `matched` counts returned bulletins. `paging_complete` covers the one selected page. See [source notes](references/source-notes.md).

[Copyright](https://www.ecan.govt.nz/info/copyright) belongs to Environment Canterbury or its licensors. Reproduction, storage and use are for personal, informational and non-commercial purposes only. Other copying or use requires written permission.

Environment Canterbury robots.txt excludes /search, which this lookup avoids.

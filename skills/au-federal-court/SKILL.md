---
name: au-federal-court
description: "Look up recent Federal Court of Australia judgments by FCA or FCAFC citation, title or catchwords. Lists RSS publication times and links for single judges and the Full Court. Excludes decision dates, outcomes, legal advice and complete historical coverage."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Federal Court of Australia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.judgments.fedcourt.gov.au/rss/fca-judgments"
  thecolab.allowed_domains: "www.judgments.fedcourt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Federal Court of Australia judgment feed

Use the [Court's RSS feed](https://www.judgments.fedcourt.gov.au/rss/fca-judgments)
to find recently published judgments. Python 3.10+ and network access
suffice. Link the original judgment and preserve anonymised titles.
Never infer outcomes or give legal advice.

```bash
python3 skills/au-federal-court/scripts/cli.py --citation "[2026] FCAFC 169" --json
python3 skills/au-federal-court/scripts/cli.py --search "scheme of arrangement" --limit 2
python3 skills/au-federal-court/scripts/cli.py --court FCA --limit 2 --offset 1 --json
```

Use a complete neutral citation on its own or search title and description
for a case-insensitive substring. `matched_in` identifies where it occurred.
Some entries lack descriptions. Keep the partial coverage warning. Omit
both options to browse newest first. Filter by `FCA` for single judges or
`FCAFC` for the Full Court.

**Publication times differ from decision dates.** Report the RSS timestamp
with its original UTC offset. The JSON provenance envelope includes UTC
retrieval time, oldest and latest publication, feed total, in-scope count,
matches and rows returned. One fetch reads the feed. Use `next_offset`
with `--offset` and `--limit` (1–100, default 10) to read further matches.
A slice omitting any matches has `paging_complete` false. Results can move
between calls. Feed coverage has no guaranteed start date or completeness.

A search, court or citation that matches nothing in the feed exits 2, and so
does an invalid filter. The message counts any blank descriptions. Access refusals exit 4, network
errors 5, invalid feeds 6. A feed listing no judgments also exits 6.
Check the Court for other coverage. See [source notes](references/source-notes.md).

Credit the Federal Court of Australia and link the source. Follow the
[Court's copyright statement](https://www.fedcourt.gov.au/copyright).
Keep material unaltered. Limit feed use to personal non-commercial or
internal organisational use unless separately authorised. The separate
commercial provision for judgments and excerpts requires unaltered text,
acknowledgment of the Court and source, and separate attribution for added
commentary. Do not extend that provision to RSS metadata.

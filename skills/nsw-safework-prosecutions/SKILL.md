---
name: nsw-safework-prosecutions
description: "Look up Australian workplace safety prosecution summaries from SafeWork NSW by employer, topic or year. Returns case headings, dates and the full published outcome including penalties. No nationwide or pending cases."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "SafeWork NSW"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.safework.nsw.gov.au/compliance-and-prosecutions/prosecutions"
  thecolab.allowed_domains: "www.safework.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# SafeWork NSW prosecutions

Search the [published summaries](https://www.safework.nsw.gov.au/compliance-and-prosecutions/prosecutions)
of prosecutions with findings of guilt and convictions in New South Wales.

```bash
python3 skills/nsw-safework-prosecutions/scripts/cli.py --search Prolec
python3 skills/nsw-safework-prosecutions/scripts/cli.py --search "5 August 2026" --json
python3 skills/nsw-safework-prosecutions/scripts/cli.py --year 2026 --limit 2 --offset 2 --json
```

- Omit filters to browse. Search is a case-insensitive substring in a case heading
  or paragraph. Phrases accept both `and` and `&`. A full date such as
  `5 August 2026` matches a whole date in the heading or text, including
  incident dates. A mention alone does not establish who was convicted.
- Filter by the year of the **heading date**. It may differ from dates in the
  body. Preserve each summary together, including multiple parties, qualifications
  and outcomes. Quote penalty wording in context. No individual fine is inferred.
- Cite the anchored `case_url`, heading date, page modification date
  (`latest_data`, Sydney calendar) and UTC retrieval time. Include source notices
  when relevant. SafeWork NSW updates summaries quarterly and excludes spent
  penalties. Coverage is limited to this page. Absence proves nothing about a party.
- Use `--limit` 1–25 (default 5) and follow `next_offset` until `paging_finished`.
  `total` counts matching readable summaries in page order. Disclose `partial`
  and skipped anchors even on the last page. Exit 2 means invalid input or no
  match at that offset, 3 missing time zone, 4 blocked or rate limited, 5 upstream
  unavailable and 6 unverifiable data.

© State of New South Wales (SafeWork NSW). For current information go to
safework.nsw.gov.au. [CC BY 4.0 with exclusions](https://www.safework.nsw.gov.au/about-us/copyright)
for third-party material, images and official marks. Text is extracted and
whitespace normalised. See [terms](https://www.safework.nsw.gov.au/about-us/terms)
and [source notes](references/source-notes.md).

A summaries section without readable cases exits 6. A filter miss exits 2, or 6 if skipped entries could match.

---
name: au-question-time
description: "Search Australian federal Question Time by sitting date, chamber, topic, opening speaker or words in Hansard. Read questions without notice and answer blocks via OpenAustralia. Excludes written questions, committees and recorded votes."
license: MIT
compatibility: "Requires Python 3.10+, Sydney time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "OpenAustralia Foundation"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://data.openaustralia.org.au/origxml/"
  thecolab.allowed_domains: "data.openaustralia.org.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian federal Question Time

Run from the repository root with a chamber and Canberra sitting date.

```bash
python3 skills/au-question-time/scripts/cli.py house 2026-11-26 --search "gas industry"
python3 skills/au-question-time/scripts/cli.py senate 2026-11-26 --json
```

Search uses a case-insensitive substring in the topic, opening speaker
or any single paragraph. Omit it for all structured question and answer
blocks in Questions Without Notice. Opening speakers also match given name
then surname, with optional middle names. A match can be an interjection.

- Cite chamber, sitting date, topic, block position, page, file URL and
  retrieval time. Flag a proof copy (`proof_flag` of 1) as provisional.
  The community archive can lag or retain earlier versions. Check
  [Parliament](https://www.aph.gov.au/) for corrections.
- Keep speaker labels and paragraph order. Only the opening speaker is
  identified separately. `opening_party` and `opening_electorate` give the
  Hansard party code and electorate or Senate area at that sitting when
  supplied. Check each label before attributing words.
  Blocks can contain other speakers and procedural exchanges. Never pair
  questions and answers by index or shared heading.
- Include total blocks, returned count and any skipped positions.
  Report any `coverage_issues` alongside readable matches. Block positions
  count recognised blocks only. A miss in a partial transcript exits 6. Missing
  or empty files and absent sections leave coverage unknown.
  See [source notes](references/source-notes.md).

[OpenAustralia licensing](https://www.openaustralia.org.au/api/) identifies
Commonwealth of Australia parliamentary material as
[CC BY-NC-ND 3.0](https://creativecommons.org/licenses/by-nc-nd/3.0/).
Credit Commonwealth of Australia, Hansard via OpenAustralia Foundation,
and link to the source file. Use non-commercially. Preserve quotations
unchanged and do not distribute adaptations. Contact OpenAustralia before
large-scale use. No transcript excerpts or member names are bundled as data.

A search with complete coverage and no matches exits 0. A file without
structured question or answer blocks leaves coverage unknown and exits 6.

---
name: nz-lawyers
description: "Search the New Zealand Law Society register by lawyer name for public matches, workplace, city and register links. Read the regulatory details, admission and real estate services wording on a linked profile. No contact data, legal advice or independent licence determination."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "New Zealand Law Society"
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
  thecolab.source_url: "https://www.lawsociety.org.nz/registry-lookup/"
  thecolab.allowed_domains: "www.lawsociety.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand lawyer register

Search the [Law Society registry lookup](https://www.lawsociety.org.nz/registry-lookup/)
by name. Use at least three characters. Quote multiword searches. The Society
can return a broad set, including names with different spellings. Use one
page at a time. `name_contains_terms` checks whether every search word occurs
as a whole word in the displayed name, including preferred names. It ignores
case, accents and quotes and treats dashes as spaces. This check preserves
the Society’s order and totals and cannot establish identity.

```bash
python3 skills/nz-lawyers/scripts/cli.py Smith --json
python3 skills/nz-lawyers/scripts/cli.py Brook --page 2 --json
python3 skills/nz-lawyers/scripts/cli.py Brook --record 1 --json
```

- Use `--page` from 1. `total` is the reported match count, `page_count` the rows
  on this page and `returned` the rows supplied. `next_page` is null at the end.
  `paging_complete` means no later page. Check `all_matches_returned` before
  presenting an answer as the full search.
- `--record` selects one position on that page, starting at 1. Check the returned
  name and profile link again. Unreadable or duplicate rows retain their
  original positions in `skipped` and count towards `page_count`. Report
  `skipped_count` and any skipped labels. Order can change and different people can share
  a name. The listing may include a preferred name in parentheses.
- Quote the regulatory wording including qualifications and negatives. Cite
  the profile URL and UTC retrieval time. Certificate dates in the text are
  day/month/year in New Zealand. For current-certificate wording, `issued`
  and `expires` repeat the published dates in ISO format. The register gives
  no record update time. Empty workplace or city means unknown. A missing
  match does not establish that someone is unlicensed.
- Use only for public professional lookups. No contact details or bulk
  collection. Zero matches exit 0. Exit 2 covers invalid queries, pages or record numbers, 4 blocked or
  throttled access, 5 network failure and 6 inconsistent or incomplete data.

© New Zealand Law Society. The [website terms](https://www.lawsociety.org.nz/about-us/contact/privacy-copyright-and-disclaimer/)
describe general information, disclaim accuracy and completeness and give no
general licence for republication or commercial use. Check permission before reuse.
See [source notes](references/source-notes.md).

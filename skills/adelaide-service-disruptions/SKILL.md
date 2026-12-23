---
name: adelaide-service-disruptions
description: "Find current and future Adelaide Metro service disruptions in South Australia by route or title, including stop changes, cancellations, listed dates and individual notices. No live predictions or journey planning."
license: MIT
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "Adelaide Metro – Department for Infrastructure and Transport, South Australia"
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
  thecolab.source_url: "https://www.adelaidemetro.com.au/routes-and-schedules/disruptions"
  thecolab.allowed_domains: "www.adelaidemetro.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Adelaide Metro disruptions

Run from the skill folder with Python 3.10+, time zone data and the repository library.
Adelaide Metro sometimes refuses cloud servers. Run it from a home connection
if that happens. Space requests out and stop on rate limits.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --route 171 --text "King William" --json
python3 scripts/cli.py --notice stop-closure-stop-w1-currie-st-south-side-from-tuesday-29-december-2026
```

- List the disruption index or combine an exact affected route code with a
  case-insensitive title fragment. Both filters are optional. Route codes
  can have suffixes. The filters do not search notice bodies.
- Use the returned `slug` for one public notice. Replace expired examples
  with a current entry. A null link means the index did not supply a public
  URL. Keep the listing and cite the index. Never derive dates from slugs.
- Report the source, retrieval time, listed group, date range and affected
  routes. The index has no reliable update time. “Current” and “future” are
  Adelaide Metro's labels. Flag entries past their listed end date. Ongoing
  means an end date is unknown. Report any partial coverage, skipped
  count and affected listing positions or links. A missing result leaves
  service unknown. A search miss with skipped listings exits 6.
- For specific changes quote the relevant notice wording, exceptions and
  publication time. Give the update time when listed. Otherwise
  `updated_local` is null and `latest_data` is the publication time.
  Times are Australia/Adelaide (ACST or ACDT).
  Text extraction omits maps, links and layout. Refer to the notice URL.
  No live departures or confirmation of conditions.

Credit Adelaide Metro – Department for Infrastructure and Transport, South Australia.
The [copyright page](https://www.adelaidemetro.com.au/copyright-and-privacy)
states [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/),
excluding the piping shrike emblem, images and trademarked material.
Third-party rights may apply. The CLI and trimmed fixtures select and
reformat the material. See [source notes](references/source-notes.md).

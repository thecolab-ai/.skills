---
name: act-myway-fares
description: "Check Canberra, Australia bus and light rail fares, daily caps, off-peak times, free transfer conditions and MyWay+ default fare notices by passenger class. No journey pricing, eligibility checks or balance access."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.place: "canberra"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport Canberra"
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
  thecolab.source_url: "https://www.transport.act.gov.au/tickets-and-myway/fares"
  thecolab.allowed_domains: "www.transport.act.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canberra bus and light rail fares

Read [Transport Canberra’s fares](https://www.transport.act.gov.au/tickets-and-myway/fares). All amounts are AUD. Times are local to Canberra (Australia/Sydney).

```bash
python3 skills/act-myway-fares/scripts/cli.py --category adult
python3 skills/act-myway-fares/scripts/cli.py --category tertiary --json
python3 skills/act-myway-fares/scripts/cli.py --json
```

Choose `adult`, `concession`, `school` (primary and secondary), `tertiary`, `ticket` (single use) or `card` (new card fee). Omit the category for every section.
Printed section headings and phrases such as `single-use ticket`, `school student` and `tertiary student` also work. Student alone is ambiguous.

- Report the relevant `lines` together with the qualifications in `meta.overview`, `conditions`, `default_fares` and `auto_top_up`. **Default charges are listed alongside a transition notice suspending them.** Do not present them as currently applied. Keep the free travel exception with transfer wording and the financial year with the tertiary cap.
- Preserve the concession weekend cap asterisk. Its meaning is unclear. The school day footnote belongs to the student section. Check the linked [concessions](https://www.transport.act.gov.au/tickets-and-myway/concessions) and [conditions](https://www.transport.act.gov.au/tickets-and-myway/fares/conditions) for full details. No personalised fare, entitlement check, infringement, account access or payment.
- Cite the source URL, schedule start (`effective_from`), page modification (`latest_data`) and UTC retrieval time. Individual measures can start later. `total` counts all fare sections, `returned` counts the selected sections and `paging_complete` covers the one page.
- Report `meta.skipped` and `meta.skipped_rows` when a section cannot be verified. Selecting only a damaged section fails. The optional `conditions_url` and `concessions_url` in `meta` are links from the page.
- Exit 2 indicates invalid input, 3 missing time zone, 4 blocked, 5 network failure and 6 unverifiable terms or dates. The site can refuse cloud servers. Run from a home connection if blocked. See [source notes](references/source-notes.md).

© ACT Government. The [copyright and disclaimer](https://www.transport.act.gov.au/copyright-and-disclaimer) allows downloading, displaying, printing and copying material in unaltered form for personal use or non-commercial use within your organisation. Other use, adaptation, publication, distribution and commercial reuse require permission. Link to the original and respect those restrictions.

Transport Canberra robots.txt excludes /search and requests 20 seconds between page requests.

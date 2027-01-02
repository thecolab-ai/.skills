---
name: nz-council-grants
description: "Check current and upcoming New Zealand council grant and community funding rounds on the Nelson, Hamilton, Tauranga, Palmerston North, Napier and Queenstown Lakes SmartyGrants portals. Read published opening times, deadlines and links. No eligibility checks, forms or applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "nelson,waikato,bay-of-plenty,manawatu-whanganui,hawkes-bay,otago"
  thecolab.category: "government"
  thecolab.source_owner: "Participating New Zealand councils via SmartyGrants"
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
  thecolab.source_url: "https://ncc.smartygrants.com.au/"
  thecolab.allowed_domains: "hamilton.smartygrants.com.au,napier.smartygrants.com.au,ncc.smartygrants.com.au,pncc.smartygrants.com.au,qldc.smartygrants.com.au,tauranga.smartygrants.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ council grant rounds

Read one council's public SmartyGrants index. Run from the skill folder.
Some portals refuse cloud servers. Use a home connection if blocked and stop
if the site rate limits requests.

```bash
python3 scripts/cli.py nelson
python3 scripts/cli.py nelson --search "Tuku 27 Whakatu" --json
python3 scripts/cli.py tauranga --json
python3 scripts/cli.py hamilton --json
python3 scripts/cli.py palmerston-north --json
python3 scripts/cli.py napier --json
python3 scripts/cli.py queenstown-lakes --json
```

- Optional `--search` matches a phrase in round titles on this index.
  Council names and search phrases ignore case, macrons, quotes and
  dash styles. A title miss on a populated index exits 2.
- Keep the council's Current Rounds and Upcoming Rounds labels and quote
  the printed dates, times and NZST or NZDT zones. Keep "midnight (start of
  day)" and "midnight (end of day)" distinct. Use Pacific/Auckland time.
  A null opening or closing time means the portal did not state one.
- Report the title, opening statement, closing time if supplied, round link,
  council index URL and UTC retrieval time. No index update date is given.
  Leave live availability and individual eligibility unknown. The list can
  include enquiries, revised forms and other non-grant entries.
- JSON `results` contains sections with ordered `rounds`. With no listings,
  it is empty and `meta.note` includes the council notice when supplied.
  `meta.annual_window`, when printed by Queenstown Lakes, gives general
  recurring timing only. Keep this separate from dated rounds.
  `meta.total` counts all listings on that portal, including unreadable
  listings. Report `returned` and, when `partial`, `skipped_count` and `skipped`.
  The index does not cover every council
  funding programme. Warn on passed deadlines or openings still shown as
  upcoming. Missing round headings or an unrecognised notice are errors.
- No login, applications, form access or checks of personal information.
  See [source notes](references/source-notes.md) for all six public portals.

## Reuse

Credit the council and link to each source. No common open licence was
identified for the portal listings. Check permission before redistribution
or commercial reuse.

- [Hamilton](https://hamilton.govt.nz/terms-of-use) limits use to personal,
  informational, non-commercial purposes. Other copying requires permission.
- [Tauranga](https://www.tauranga.govt.nz/terms-of-use) permits personal,
  informational and non-commercial use. Acknowledge copyright, reproduce
  accurately and avoid misleading or derogatory use. Obtain express written
  permission to reproduce, frame or reformat on another site.
- [Palmerston North](https://www.pncc.govt.nz/SiteInfo/TermsConditions)
  describes most material on its website as Creative Commons with written
  attribution. Verify the licence for the specific item. The external
  portal provides no blanket reuse permission.

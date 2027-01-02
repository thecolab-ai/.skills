---
name: nz-beach-dog-rules
description: "Look up New Zealand council wording for dogs on named beaches in Whangārei, Kāpiti Coast or Tauranga. Find leash hours, seasonal restrictions, bans and section boundaries by place name. No point checks, live access or permission decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland,wellington,bay-of-plenty"
  thecolab.category: "government"
  thecolab.source_owner: "Whangārei District, Kāpiti Coast District and Tauranga City Councils"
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
  thecolab.source_url: "https://www.wdc.govt.nz/Services/Dogs-Animals/Dog-areas/Dogs-on-beaches"
  thecolab.allowed_domains: "www.wdc.govt.nz,www.kapiticoast.govt.nz,www.tauranga.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dogs on NZ beaches

Use a district and a distinctive place name to find the council's beach guidance.
Run from the skill folder.

```bash
python3 scripts/cli.py whangarei Uretiti
python3 scripts/cli.py kapiti "Waikanae Beach" --json
python3 scripts/cli.py tauranga Omanu --json
```

Search checks area headings, boundary descriptions and conditions. It ignores case,
spacing, punctuation and macrons and drops a final “Beach” from longer searches.
Use at least three characters. Narrow searches matching more than five sections.

Report all matches with their headings, exact limits, time bands and applicable
`meta.context`. Keep extracts short and cite the council page. A boundary name can
appear in several entries with different rules on either side. A text match
cannot establish access for a specific dog, date or point. No match means unknown.
Never give a permission verdict.

- Whangārei lists year-round off-leash sections and coastal bans separately.
  Preserve the general summer wording alongside those named exceptions.
- Kāpiti lists five summer sections and four groups of year-round areas.
  Winter maps, wildlife restrictions and DOC reserve rules are outside this lookup.
- Tauranga covers beach paragraphs and a shared on-leash list. An area listed
  in that group may be unrelated to the search. See the page for maps and
  disability assist dog exceptions.

JSON counts sections searched (`total`) and returned. There is no paging.
`latest_data` is the page update date where present, otherwise null.
Hours and seasons use Pacific/Auckland time. Retrieval time is UTC. Current
signs and temporary changes are unknown. See [source notes](references/source-notes.md).

## Copyright and reuse

- [Whangārei](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright)
  permits personal, informational, non-commercial use. Obtain permission for other copying or republication.
- [Kāpiti](https://www.kapiticoast.govt.nz/legal-notices/copyright-and-conditions-of-use/)
  reserves copyright. Use only as permitted by the Copyright Act 1994. Republishing any substantial part requires prior written permission.
- [Tauranga](https://www.tauranga.govt.nz/terms-of-use) limits use to personal,
  informational, non-commercial purposes. Acknowledge copyright and source,
  reproduce accurately and avoid derogatory or misleading use. Republishing,
  framing or reformatting on another site requires express written permission.

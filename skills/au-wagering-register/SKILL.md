---
name: au-wagering-register
description: "Check Australia's ACMA register of licensed interactive gambling providers by trading name, licence holder, licensing authority or exact website host. Returns the published licensing authority and register date. No legal or safety verdict."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Communications and Media Authority"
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
  thecolab.source_url: "https://www.acma.gov.au/check-if-gambling-operator-legal"
  thecolab.allowed_domains: "www.acma.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian interactive gambling register

Look up published names and licensing authorities in the [ACMA register](https://www.acma.gov.au/check-if-gambling-operator-legal).
Run one query from the repository root. Only ACMA is contacted.

```bash
python3 skills/au-wagering-register/scripts/cli.py --trading-name "Bet You Can"
python3 skills/au-wagering-register/scripts/cli.py --holder "Tabcorp ACT" --json
python3 skills/au-wagering-register/scripts/cli.py --authority "ACT Gambling & Racing Commission" --json
python3 skills/au-wagering-register/scripts/cli.py --host www.tab.com.au --limit 2 --json
python3 skills/au-wagering-register/scripts/cli.py --host www.tab.com.au --limit 2 --offset 2 --json
```

Name and authority filters ignore case, accents and quotes and treat dashes
as spaces. Searches can include extra spaces or omit periods and parentheses.
Use a bare, exact hostname including any
`www` prefix. A host may cover different paths, entities or authorities. Keep the
published URL text and all trading name qualifiers, including restrictions on
operations. “No current URL” produces a null host.

Report the source link, ACMA page update with its published offset, UTC retrieval
time and each matching row. `authority_url` is the published government link
when recognised, otherwise null. Links are never visited. Report partial
coverage and the skipped rows in `meta.warning` when present. Counts and
offsets then cover readable matches only. Use `--limit` (1–25, default 10) and the zero-based
`next_offset` until `paging_finished` is true. The total counts matching entries.

A match gives no assurance of current licence status, identity, legality or safety.
A register with headings alone exits 6. Invalid input or no match in a populated register exits 2. Blocked requests exit 4, connection failures 5
and incomplete or changed data 6. Treat all errors as unknown.

Australian Communications and Media Authority © Commonwealth of Australia.
[CC BY 4.0 with exceptions](https://www.acma.gov.au/copyright-notice) including
logos, trademarks and third-party material. Results are filtered and reformatted.
[ACMA disclaimer](https://www.acma.gov.au/disclaimer) · [Source notes](references/source-notes.md)

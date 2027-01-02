---
name: nz-border-protection-notices
description: "Look up New Zealand Customs border protection notices: whether a brand, trade mark, copyright work, character or geographical indication has a notice lodged with Customs against counterfeit or pirated imports, who holds it, and the accepted, re-accepted and expiry dates and goods classes printed in it. Use for questions such as whether Lacoste, Nike or Disney has a Customs border notice and when it expires. Not a trade mark register search, not a ruling on whether goods are fake or may be imported, and not other prohibited or restricted imports."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "New Zealand Customs Service"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.customs.govt.nz/business/import/import-prohibited-and-restricted-imports/intellectual-property-rights-and-border-protection-notices"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Customs border protection notices

A rights holder can lodge a notice asking Customs to detain suspected counterfeit or pirated
imports. This finds a notice and gives what it prints.

```bash
python3 skills/nz-border-protection-notices/scripts/cli.py search lacoste
python3 skills/nz-border-protection-notices/scripts/cli.py search disney --kind copyright --json
python3 skills/nz-border-protection-notices/scripts/cli.py search --since 2026-12-01 --limit 10
python3 skills/nz-border-protection-notices/scripts/cli.py read https://www.customs.govt.nz/media/jv0fzbpg/lacoste-tm.pdf --json
```

1. `search` takes words from the holder's name or Customs' short summary. Every word must
   start a word there. `--kind` is `trade-mark`, `copyright` or `geographical-indication`.
2. `read` opens one notice by the address `search` printed. Addresses change when a notice is
   replaced, so search first.

A holder often has both a trade mark notice and a copyright notice, or several. Read each one
that fits.

## Reading the answer

- `entries` holds each trade mark, work or indication with its own dates. They can expire on
  different days, so name the one asked about.
- `accepted`, `last_reaccepted` and `expires` are the dates printed in the notice.
  `published` is only when Customs last put the document on its site.
- `expiry_date_passed` compares the printed date with today in New Zealand. Customs still lists
  some notices past it. Say both, and send the person to Customs.
- `classes` are the goods the mark is registered for, as printed there.
- `name` is null when a mark is shown only as a picture. Some copyright notices are mostly
  pictures: `meta.partial` is true and the note names the pages.
- The summary may not list every mark. If a brand is not found, try the owner company's name.
- No match does not mean there are no rights, that goods are genuine or that they may be
  imported. A match does not mean a given item is fake. Do not give either verdict.
- The holder's agent and contact details are left out. The document has them.

This is Customs' list only. The registers of the Intellectual Property Office of New Zealand
hold the rights themselves. For registered wine and spirit names, `nz-geographical-indications`
covers the register.

See `references/source-notes.md` for the document layouts.

## Terms

Customs publishes this under the [Creative Commons Attribution 4.0 licence](https://creativecommons.org/licenses/by/4.0/):
[copyright](https://www.customs.govt.nz/about-us/about-this-website/copyright) and
[terms of use](https://www.customs.govt.nz/about-us/about-this-website/terms-of-use).
Keep this attribution: "This work is based on/includes New Zealand Customs data which is
licensed by New Zealand Customs Service for re-use under the Creative Commons Attribution
4.0 International licence." Logos and third-party material are not covered. Customs says
the site is general information, not legal advice, and may change without notice.

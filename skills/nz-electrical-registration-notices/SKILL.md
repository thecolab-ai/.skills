---
name: nz-electrical-registration-notices
description: "Look up what each New Zealand electrical registration class may and must not do (limits of work), the minimum standards to be registered in it, when it commenced, and what the Electrical Workers Registration Board (EWRB) has announced about registration, licensing and rule changes. Covers electricians, installers, inspectors, engineers, service technicians, line mechanics and the endorsed classes. Not for checking whether a person is licensed, processing times, fees, or advice on whether someone may do a job."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Electrical Workers Registration Board"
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
  thecolab.source_url: "https://www.ewrb.govt.nz/about-us/our-board/rules-of-the-board/secondary-legislation/"
  thecolab.allowed_domains: "www.ewrb.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Electrical registration classes and notices

Reads the [Electrical Workers Registration Board](https://www.ewrb.govt.nz/about-us/our-board/rules-of-the-board/secondary-legislation/)
notice that sets the registration classes, its summary of changes, and its news. Run from the skill folder:

```bash
python3 scripts/cli.py classes --search electrician
python3 scripts/cli.py class electrician --json
python3 scripts/cli.py class "electrician mining"
python3 scripts/cli.py provisions --search revoked
python3 scripts/cli.py news --search registration --since 2026-01-01
python3 scripts/cli.py news --category legislation --limit 5 --json
python3 scripts/cli.py read next-phase-of-registration-changes-commences-1-september-2026
```

| Command | Answers |
|---|---|
| `classes` | every class, its item number and the date it commenced |
| `class NAME` | limits of work, minimum standards and the Board's summary of what changed |
| `provisions` | the notice's clauses: commencement, revocation, transition, links to the Gazette |
| `news` | announcements in the "registration" and "legislation" feeds, newest first, 20 by default |
| `read ADDRESS` | the full text of one announcement from `news` |

## Answering

- An exact class name returns that class. Other words must all be in the name, so `mining` returns several classes.
  `meta.related_classes` lists the endorsed versions of the class.
- Always pass on `board_summary`. Four classes (Electrician, Electrical Installer, Electrical Service Technician,
  Electrical Appliance Serviceperson) got new limits on 1 September 2026, but the Board says people who already held
  them keep the 2019 limits until they next renew their practising licence on or after that date. The 2019 notice is
  linked in `meta.all_notices`. This skill does not read its tables.
- Keep the "must not" part and the list numbers. The standards refer to them ("in place of (1) to (4)").
- For work on grid-connected solar, look at the "Mains Parallel Generation Systems" classes.
- Report the rule. Do not say whether a named person may do a job: that also depends on their licence and competence.
- Issue, commencement and revocation dates are different things. `commences` is for the class.
- Give the source link, `meta.latest_data` (page change or publication date, New Zealand time) and `meta.retrieved_at` (UTC).
- If `meta.partial` is true, say what `meta.skipped` lists. If `meta.truncated` is true, say more announcements match.

Exit codes: 2 unknown class, announcement or option, 4 blocked, 5 site unavailable, 6 page changed.

© Crown copyright. The Board allows [free reuse](https://www.ewrb.govt.nz/about-us/copyright/) with the source and
copyright acknowledged, and says its site is [not legal advice](https://www.ewrb.govt.nz/about-us/disclaimer/).
See [source notes](references/source-notes.md).

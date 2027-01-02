---
name: nt-legislation
description: "Search Northern Territory Acts in Australia by title on the In Force or Repealed register. Look up a listed in-force Act’s reprint identifier and PDF link. No advice, section text, regulations or historical versions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Northern Territory Office of the Parliamentary Counsel"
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
  thecolab.source_url: "https://legislation.nt.gov.au/en/LegislationPortal/Acts/By-Title"
  thecolab.allowed_domains: "legislation.nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory Acts

Find titles on one tab of the [Acts register](https://legislation.nt.gov.au/en/LegislationPortal/Acts/By-Title).
Return the register label, source and UTC retrieval time. **These undated
listings are a guide only.** No inference about currency, commencement,
application or historical effect. No legal advice or section text.

```bash
python3 scripts/cli.py "Tenancies"
python3 scripts/cli.py "Residential Tenancies Act 1999" --exact --json
python3 scripts/cli.py "Nursing Act" --register repealed --json
```

Search ignores case and repeated spaces. The default `--register inforce`
returns matching titles and detail page links. Supply the entire listed title
including any year with `--exact`. For an exact in-force match the CLI also
checks the record and returns its PDF link, reprint identifier, agency and
remarks. Blank fields become null. The title year and reprint identifier
do not establish a version date.

The [Repealed tab](https://legislation.nt.gov.au/en/LegislationPortal/Acts/By-Title?status=repealed)
publishes unresolved links in the HTML. Here `record_url` is null even on
exact matches. Cite the index and letter. Some titles repeat and some omit
the year. Do not select one arbitrarily.

JSON `meta` contains totals for the selected tab, matches, paging completeness
and `latest_data: null`. Dates would use NT local time (ACST). Results follow
the index order. No match or bad input exits 2, access limits 4, network
errors 5 and changed or inconsistent data 6. See [source notes](references/source-notes.md).

[NT terms of use](https://legislation.nt.gov.au/en/Footer/Terms-of-Use)
permit accurate, non-misleading reuse of NT legislation without implying
official status or using the NT arms. The Territory owns copyright and can
vary or withdraw permission. Refer requests to reproduce non-legislative
material to the Attorney-General.

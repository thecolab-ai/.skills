---
name: nz-building-exemptions
description: "Retrieve New Zealand MBIE’s Schedule 1 exempt building work guide by chapter and section. Get published building consent exemption wording, limits, explanations and examples for projects such as decks, pergolas and sheds. No project-specific determinations, planning checks or separate granny flat rules."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Ministry of Business, Innovation and Employment"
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
  thecolab.source_url: "https://www.building.govt.nz/projects-and-consents/planning-a-successful-build/scope-and-design/check-if-you-need-consents/building-work-that-doesnt-need-a-building-consent/technical-requirements-for-exempt-building-work"
  thecolab.allowed_domains: "www.building.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ exempt building work guidance

Browse [MBIE's Schedule 1 guide](https://www.building.govt.nz/projects-and-consents/planning-a-successful-build/scope-and-design/check-if-you-need-consents/building-work-that-doesnt-need-a-building-consent/technical-requirements-for-exempt-building-work).

```bash
python3 skills/nz-building-exemptions/scripts/cli.py --json
python3 skills/nz-building-exemptions/scripts/cli.py 6 --json
python3 skills/nz-building-exemptions/scripts/cli.py 7.1 --json
python3 skills/nz-building-exemptions/scripts/cli.py 2.1 --json
```

- Start at the chapter index. Pass a chapter number for its contents, then a **guide section** for text. Labels such as `"Chapter 7"` and `"Section 7.1"` also work. For example, 7.1 is the deck section and cites exemption 24. Omit `--json` for text. Counts are for the unpaged index, contents or section blocks returned.
- Read `chapter_table` as MBIE’s overview. Keep professional requirements separate from the list of people who can give advice. Check the detailed section before citing a reference. If `meta.table_note` reports a disagreement, give both published numbers with their URLs and leave it unresolved.
- Preserve the heading, limits, any explanation, highlighted notes, both sets of examples, `diagram_urls` and relevant `chapter_notes` links. Report skipped items by name and count. Unnumbered notes are linked only. Some pages have other formats. Follow the source link from the chapter if the section cannot be parsed.
- Give MBIE's page URL and `latest_data` with `date_basis`. These are index or chapter updates in NZ calendar days. Individual section dates and currency of the legal text are unknown. Retrieval time is UTC.
- This is guidance only. Never decide whether a project needs consent. Other Building Code, planning, council and professional requirements may apply. The separate granny flat exemption and PDFs are outside the numbered index.
- Attribute the Ministry of Business, Innovation and Employment. [MBIE's copyright notice](https://www.building.govt.nz/about-building-performance/copyright) licenses Crown material under CC BY 4.0 unless otherwise stated. Logos, emblems, trademarks, site design and imagery are excluded.

See [source notes](references/source-notes.md) for parsing and limitations.

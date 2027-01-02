---
name: nz-certified-builders
description: "Search New Zealand Certified Builders (NZCB) business profiles and look up advertised service areas and work categories by profile slug. No contact details, marketing, licence verification or recommendations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "New Zealand Certified Builders Association"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.nzcb.nz/find-your-builder/"
  thecolab.allowed_domains: "www.nzcb.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Certified Builders directory

Find public business pages from [New Zealand Certified Builders](https://www.nzcb.nz/find-your-builder/).
Use only for an individual lookup. No lead lists, outreach or marketing.

```sh
python3 skills/nz-certified-builders/scripts/cli.py search construction --json
python3 skills/nz-certified-builders/scripts/cli.py search construction --page 2 --json
python3 skills/nz-certified-builders/scripts/cli.py search "New–Plymouth" --plain --json
python3 skills/nz-certified-builders/scripts/cli.py profile twf-construction-limited --json
```

Search returns one page of up to ten candidate business profiles, with
name, link and slug. By default the search preserves spelling, macrons
and punctuation. For a separate search, `--plain` folds case and accents,
removes quotes and turns dashes into spaces. These searches can return
different businesses. Keep the same spelling and option across pages.
The source URL shows the submitted terms.
The site controls matching and ordering. A place match in the index
does not establish coverage. Check the profile's advertised areas.
Report `skipped_count` and `skipped` if any candidates were unreadable
or had duplicate slugs. The response body has no total, date or end marker.
Always report it as partial. An empty or rejected page cannot establish
that a company is absent.

Use the returned slug for one profile's published service areas and work
categories. Null fields mean unknown. Cite the business profile, publication
timestamp with original offset, NZCB and UTC retrieval. Publication can be
years old. Current membership, builder licensing and availability remain
unverified. Do not rank providers or infer qualifications. Omit `--json`
for text.

The directory expressly prohibits using contact details for sales or
marketing. This lookup omits them. See the [privacy policy](https://www.nzcb.nz/privacy-policy/).
No open licence found. Attribute NZCB and check permission before reuse.
See [source notes](references/source-notes.md).

---
name: auckland-watercare-projects
description: "Find Auckland water supply and wastewater projects by suburb or name in Watercare’s New Zealand directory. Look up published locations, timelines, stage labels and project PDF links. Excludes outages and live construction status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Watercare Services Limited"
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
  thecolab.source_url: "https://www.watercare.co.nz/home/projects-and-updates/projects-around-auckland"
  thecolab.allowed_domains: "www.watercare.co.nz,assets.watercare.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland water and wastewater projects

Run from this skill folder. Search the published directory, then copy a
case-sensitive slug to see that project's header.

```bash
python3 scripts/cli.py search Mangere --json
python3 scripts/cli.py search Orakei
python3 scripts/cli.py project central-interceptor --json
python3 scripts/cli.py project orakei-wastewater-renewals --documents
```

- Omit the search text for the full single-page directory. Search matches a
  phrase in a title or summary, ignoring case and macrons. A project may mention
  other suburbs only in its full text. Local work remains unknown on a miss.
- If `partial` is true, report the skipped count and affected cards from the
  warning. The directory count includes skipped cards.
- Quote the location, duration and `project_status` as printed in the header.
  If Watercare leaves Status blank, report it as unknown (`null` in JSON).
  Keep uncertainty such as TBC, estimates, seasons and date ranges intact.
  Dates are local to Auckland. The UTC retrieval time is separate.
- Include the source link and warning. The directory and headers have no
  reliable as-of date. Status and completion today are unknown. For example,
  Central Interceptor has shown Construction while a heading said it was
  operational. Check the linked updates. The returned headings give context
  and omit paragraphs and notices. This directory excludes outage tracking.
- Project results include a `document_count`. Add `--documents` to include
  labelled Watercare PDF links and their section headings where published.
  These may include historical bulletins. Their contents are unverified.

[Watercare terms](https://www.watercare.co.nz/home/about-us/our-organisation/terms-of-use)
permit personal, informational or non-commercial use. Acknowledge the source
and © Watercare Services Limited. Preserve accuracy and context. Seek
permission for commercial use. Third-party material is excluded.

See [source notes](references/source-notes.md) for checks and limitations.

A directory heading without project cards exits 6. Local works remain unknown.

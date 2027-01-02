---
name: nz-public-works-notices
description: "Search LINZ's register of Public Works Act notices in New Zealand: government land being taken (compulsory acquisition) for roads, schools and other public projects. Use for: is the government taking land at this address or for this project, what does the notice say, which land parcels and how many hectares, when was it published, which section of the Act. Not legal advice, objection deadlines, compensation, council notices, or the wider New Zealand Gazette."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Toitū Te Whenua Land Information New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "high"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.linz.govt.nz/our-work/crown-property-management/public-works-act-notices"
  thecolab.allowed_domains: "www.linz.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Public Works Act notices

Reads the LINZ [Public Works Act notices register](https://www.linz.govt.nz/our-work/crown-property-management/public-works-act-notices) and the notices it links to.

```bash
python3 skills/nz-public-works-notices/scripts/cli.py list --json
python3 skills/nz-public-works-notices/scripts/cli.py list "karaka"
python3 skills/nz-public-works-notices/scripts/cli.py list --district "North Auckland" --type proclamation --json
python3 skills/nz-public-works-notices/scripts/cli.py show 2026119 --json
```

`list` gives each notice's id, project or address, type, land district and publication date. Words must all appear in one notice. `--district` takes LINZ's land districts, not regions or councils: Auckland is split into "North Auckland" and "South Auckland". An unknown district or type is an error that lists the choices.

`show` gives one notice: process, section of the Act, the wording, and the land schedules as tables.

## Reading the answer

- **The register is short and only lists some notices.** On 30 December 2026 it held two. No match means it is not on this register today. It does not mean no land is being taken. Older notices and other bodies' notices are in the [New Zealand Gazette](https://gazette.govt.nz/).
- Keep the notice type exact. A "Notice of intention to take land" is a proposal. A "Proclamation to take land" is the taking itself.
- LINZ warns that notices "may be superseded, withdrawn or may expire over time". Pass that on with the publication date.
- Quote `text` and `schedules` as written. Schedule areas and units are in the column headings. Keep land and lease schedules apart.
- Do not work out deadlines, ownership, compensation or anyone's rights. Send people to the notice, LINZ or a lawyer.
- Paragraphs with a contact person's email or phone are replaced by a marker. In a paragraph about objecting only the email or phone goes. `contact_paragraphs_left_out` counts both. The notice page has them.
- `meta.partial` is true when a row, a value in it, a later page or a schedule could not be read. `meta.warnings` names it.

LINZ sometimes sends an empty reply to cloud servers. The skill then exits 4. Try again later or from a home connection.

## Terms

Contains data from Toitū Te Whenua Land Information New Zealand, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise specified ([copyright](https://www.linz.govt.nz/copyright)). Keep the credit. See [source notes](references/source-notes.md).

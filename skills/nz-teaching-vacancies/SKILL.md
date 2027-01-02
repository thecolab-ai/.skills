---
name: nz-teaching-vacancies
description: "Search New Zealand Education Gazette teaching and early childhood vacancies by keyword, region, sector, hours, position type, remote work and suitability for beginning teachers. Look up full closing times by vacancy reference. No applications or hiring decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Ministry of Education – Education Gazette"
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
  thecolab.source_url: "https://gazette.education.govt.nz/vacancies"
  thecolab.allowed_domains: "gazette.education.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Education Gazette vacancies

Search the [Ministry of Education's public Gazette](https://gazette.education.govt.nz/vacancies)
from the skill folder. Use a reference from the results to check the full deadline.

```bash
python3 scripts/cli.py --keywords maths --beginning
python3 scripts/cli.py --sector primary --hours part-time --position permanent --beginning --json
python3 scripts/cli.py --region Waikato --page 2 --json
python3 scripts/cli.py --reference 1HB2HF --json
```

- Omit filters for the latest listings. Keywords search roles, subjects
  and schools using Gazette matching. Quote multiple words. Use the region
  names in CLI help. Keep the listed regions and remote labels together.
  A regional search can include remote jobs based elsewhere.
- Use `--remote` for roles labelled Remote / online. Combine one sector,
  hours and position type from CLI help. The Gazette groups intermediate
  schools with `primary` and composite schools with `area`. Keep any
  listed FTTE fraction with the hours.
- The beginning teacher filter requires the explicit suitability label.
  Preserve the employer, reference, title, hours and position tags as listed.
  Never infer eligibility, acceptance or continuing availability.
- Each search reads up to 20 vacancies. Report page and total. If partial,
  report the skipped count and listing references. Follow
  `next_page` with the same filters. New listings may shift page boundaries.
- Search dates lack years. Never infer one. Use the case-sensitive
  `--reference` alone to check the full deadline and posting time in
  Pacific/Auckland. `latest_data` is the posting time on detail results.
  Conflicting visible and structured deadlines fail verification.
  Retrieval is UTC. References can expire, including the example above.
  See [source notes](references/source-notes.md).

[Copyright](https://gazette.education.govt.nz/about-this-site/copyright)
covers Ministry material under CC BY 3.0 NZ with exclusions. Third-party
vacancies require permission to reproduce. Return factual fields with a link
to the Education Gazette. Omit descriptions, contact details and application
instructions. The [terms](https://gazette.education.govt.nz/about-this-site/terms-and-conditions)
disclaim endorsement and responsibility for third-party content.

A confirmed zero on page one exits 0 even with search filters. An unverified response exits 6.

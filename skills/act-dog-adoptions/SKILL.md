---
name: act-dog-adoptions
description: "Find dogs listed for adoption by Domestic Animal Services in Canberra, ACT, Australia by name, breed, sex or size. Returns listed age, size wording and profile links. No suitability assessment, reservation, application or real-time availability."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "ACT Government, Domestic Animal Services"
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
  thecolab.source_url: "https://www.cityservices.act.gov.au/pets-and-wildlife/dogs/adopt"
  thecolab.allowed_domains: "www.cityservices.act.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canberra dogs listed for adoption

From this folder, list the dogs on the ACT Domestic Animal Services page
or filter its cards locally. **Leave at least 20 seconds between lookups**
per the host's [crawl delay](https://www.cityservices.act.gov.au/robots.txt).

```bash
python3 scripts/cli.py
python3 scripts/cli.py staffy --sex female --size medium --json
```

Name or breed text matches a case-insensitive substring. A breed search
like `Kelpie cross` also matches `Kelpie X`. Keep the published breed
wording in the answer. Optional sex
(male, female) and size (small, medium, large, "extra large") filters
require an exact category match. Filters ignore accents, quotes and dash
variants, so `--size extra-large` works. Use the ACT size labels as printed.

- Cite [the official list](https://www.cityservices.act.gov.au/pets-and-wildlife/dogs/adopt),
  profile links, page generation time and UTC retrieval time. The server
  does not specify a zone. The freshness check interprets generation time
  as Canberra local time (Australia/Sydney including daylight saving).
  Listing dates are unknown (`latest_data` is null). A listed dog may
  already be unavailable. `photo_url` links to the card photo when present.
  Link only. No applications, holds or suitability advice.
- JSON `meta.total` is the published page count and `returned` counts
  matches. Disclose partial results and skipped cards. Exit 2 means invalid
  input or no match in a populated list, 3 missing time zone data, 4 blocked, 5 unavailable,
  6 changed or incomplete data. Pages older than a day carry a warning.
- [ACT Government copyright](https://www.cityservices.act.gov.au/copyright)
  allows unaltered copies for personal use or non-commercial use within
  an organisation. Other copying, adaptation, publication, distribution
  or commercial use requires permission. Return the factual fields as
  published and link to profiles. MIT applies to the code only.

See [source notes](references/source-notes.md).

If a filter finds no match and any records were skipped, the command exits 6.
A published count of zero with an empty listing exits 0 and warns that availability is unknown. A missing count, conflicting cards or unexpected listing content exits 6.

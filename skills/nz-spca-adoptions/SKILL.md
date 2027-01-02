---
name: nz-spca-adoptions
description: "Find cats, kittens, dogs, puppies, small animals and farm animals listed for adoption by SPCA New Zealand. Search public profiles by centre and species for age, breed, sex where shown and location. Personal non-commercial use only. No applications or availability guarantees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "RNZSPCA"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://www.spca.nz/adopt"
  thecolab.allowed_domains: "www.spca.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# SPCA New Zealand adoptions

**© RNZSPCA or its licensors.** The [website terms](https://www.spca.nz/terms-and-conditions)
allow personal, informational and non-commercial use with a prominent written
acknowledgement of RNZSPCA's rights. Include this acknowledgement in answers.
Do not reproduce photographs.

Run from the skill folder. Get the live centre codes first. The Mangere
and Hobsonville centres have separate codes.

```bash
python3 scripts/cli.py --centres --json
python3 scripts/cli.py --species dogs --centre wellington-centre
python3 scripts/cli.py --species dogs --page 2 --json
```

- Omit filters for all listings. Species groups are `cats`, `dogs`,
  `small-animals` and `farm-animals`. A centre can be a vet partnership.
- Quote the animal's profile link and the published age and sex/breed label.
  Some labels give the breed alone. Never infer sex or an exact birth date.
- Count profiles. A profile can cover multiple animals and SPCA says some
  kittens are unlisted. The site gives no listing dates. Retrieval is UTC.
  No result verifies current availability or puts an animal on hold.
- Each call reads one page. Start at page 1 and pass `meta.next_page` to
  `--page` with unchanged filters until `meta.complete`. The total stays
  unknown until the last page. Listings can move between requests.
- Unknown filters, no matches or incomplete responses are errors.
  See [source notes](references/source-notes.md) for parsing details.

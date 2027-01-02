---
name: nz-occupation-pay
description: "Look up New Zealand occupation pay estimates by career category and job title on Tahatū Career Navigator. Shows typical yearly, hourly and weekly NZD ranges before tax. Excludes individual pay, negotiated rates and visa requirements."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Tertiary Education Commission"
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
  thecolab.source_url: "https://tahatu.govt.nz/work/explore-career-ideas"
  thecolab.allowed_domains: "tahatu.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tahatū occupation pay

This site refuses most cloud servers. Run from a home connection in New Zealand.
From this directory, list categories and then copy a category slug into pay.

```bash
python3 scripts/cli.py categories --json
python3 scripts/cli.py pay 106-electrical --find electrician
python3 scripts/cli.py pay 123-farming-and-fishing --json
```

Search English or Māori titles by case-insensitive fragment within that category.
Plural titles also match. If no primary title matches, check Tahatū’s alternate titles
(e.g. `--find sparky`). Quote `matched_alternate_title` alongside the primary job if present.
Leave out `--find` for all titles. A category displaying 0-0 of 0 with an
empty occupation list returns a warning. An empty directory or unconfirmed
category exits 6. Exit 2 reports a search with no match in a populated category.
If records were skipped and no match can be verified, exit 6 means the result
is unknown. Cite the linked career idea with its before-tax annual NZD range.
The top-level pay fields remain yearly. Optional `hourly` and `weekly` objects
carry the same low and high fields directly from Tahatū. Null means unknown.
These are the middle bounds shown as “Most common”, not the outer bounds,
a median or an advertised salary. The page may round figures to thousands.
[TEC describes the estimates](https://tahatu.govt.nz/our-data) as career
information. Do not use them to set or negotiate pay or for visa applications.

Always include the [category source](https://tahatu.govt.nz/work/explore-career-ideas),
UTC retrieval time and page publication date. **The observation period and
freshness of each estimate are unknown.** Check `partial` and name any
`skipped` occupations. Counts cover one full directory or category before
filtering. See [source notes](references/source-notes.md).

[Terms](https://tahatu.govt.nz/terms-and-conditions) and
[content reuse](https://tahatu.govt.nz/using-our-content) apply. Credit the
Tertiary Education Commission via Tahatū Career Navigator under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Retain the returned
attribution and indicate any further changes. Separate third-party rights
apply. No images, branding or third-party job advertisements are included.

The site returned HTTP 404 for robots.txt, so no crawler rules were published there.

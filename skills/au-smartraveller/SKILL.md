---
name: au-smartraveller
description: "Look up Australian Government Smartraveller travel advice for New Zealand and other destinations, including overall level, regional warnings, update text, date and official link. For Australians. No travel clearance or safety verdict."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Australian Department of Foreign Affairs and Trade"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.smartraveller.gov.au/destinations-export"
  thecolab.allowed_domains: "www.smartraveller.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian travel advice from Smartraveller

Read the Department of Foreign Affairs and Trade's [Smartraveller
website](https://www.smartraveller.gov.au/destinations) for Australians
travelling overseas. Use safetravel-nz for advice from the NZ Government.

```bash
python3 scripts/cli.py "New Zealand"
python3 scripts/cli.py Indonesia --json
```

Search by part of a published destination name, ignoring case and accents.
NZ, UK, US, USA, UAE, PNG and Turkey match only the corresponding full
directory title. Dotted abbreviations with spaces also work. To search
for those letters inside names, add `--substring`. Use full names for
other countries. Check every returned name before quoting.

- Keep the overall level with the regional advice levels, latest update,
  qualifications and destination link. Local advice may be higher. The
  export only summarises the page. Check the full page before travel.
  Never infer safety or entry clearance from a level or missing match.
- Cite the Department of Foreign Affairs and Trade's Smartraveller website
  at www.smartraveller.gov.au, each directory update date and UTC retrieval
  time. Flag updates over 90 days old. The API change timestamp has no
  stated time zone and can differ from the published update date.
- Report skipped or inconsistent entries and any partial result. The
  generic No travel advice link is excluded. No cache. Exit 2 indicates
  invalid input or no match, 3 missing time zone data, 4 blocked or rate
  limited, 5 network failure and 6 unverifiable data.

[DFAT copyright terms](https://www.smartraveller.gov.au/copyright)
specify the latest Creative Commons Attribution licence except for marks,
logos, the Commonwealth Coat of Arms and otherwise noted material. Separate
digital download terms require prior written consent for commercial use,
permit only formatting edits and prohibit political use. See
[source notes](references/source-notes.md).

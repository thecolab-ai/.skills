---
name: nz-banned-directors
description: "Check New Zealand Companies Office disqualified director listings by name, with published criteria and start and end dates. Excludes contact information, historical bans, identity confirmation, legal advice and clearance."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "New Zealand Companies Office"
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
  thecolab.source_url: "https://app.companiesoffice.govt.nz/companies/app/ui/pages/individual/search?roleType=DDIR"
  thecolab.allowed_domains: "app.companiesoffice.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ banned directors

Search the [Companies Office register](https://app.companiesoffice.govt.nz/companies/app/ui/pages/individual/search?roleType=DDIR)
for one name at a time. Use only for permitted individual lookups.
The search preserves macrons, converts curly apostrophes and dashes to
ordinary punctuation and removes enclosing curly quotes. Literal straight
quotes passed in the argument are preserved because they can change the
results. Quote the spelling actually searched if the caution reports a change.

~~~sh
python3 scripts/cli.py Lee --json
python3 scripts/cli.py James --page 2 --json
~~~

A name match can refer to someone else or an alias. **Identity and eligibility
remain unknown.** The [Companies Office explanation](https://companies-register.companiesoffice.govt.nz/help-centre/complying-with-the-law/banned-directors/)
says some prohibitions may be absent, current bankruptcies are excluded and
listings are removed on expiry. An empty search provides no clearance.

- Return only listed names, the source criterion (null when blank), displayed
  start and end dates as calendar dates, and flags for aliases and comments.
  Check the original entry at the indicated position for context before use.
  Do not infer the meaning of a long end date. Omit addresses and comment text.
- Each request reads one page of up to 25 listings. Report the total, page,
  next page and partial coverage whenever more than one page exists. Positions
  may change between requests. Never merge by name. If a listing is unreadable,
  report `meta.skipped_count` and the register positions in `meta.skipped`.
  Even one page can be partial.
- JSON includes the exact search URL, publisher, register page generation time
  in New Zealand time and UTC retrieval time. The underlying update date is unknown.
- A confirmed no-match page exits 0. Exit 2 means invalid input, 4 blocked or limited, 5 unavailable,
  6 changed or incomplete data. Flag reports over an hour old. Never retry a block.

[Copyright](https://www.companiesoffice.govt.nz/about-us/copyright/) is Crown
copyright, CC BY 4.0 unless otherwise stated. Credit MBIE and respect
[privacy](https://www.companiesoffice.govt.nz/about-us/privacy/).
robots.txt disallows automated access to this path; check that your use is allowed.
See [source notes](references/source-notes.md).

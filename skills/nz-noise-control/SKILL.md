---
name: nz-noise-control
description: "Look up New Zealand noise complaint phone numbers, hours and callback or dispatch wording for Hamilton, Tauranga, Dunedin, Palmerston North, Whangārei and Horowhenua. No reports, legal assessments or response guarantees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato,bay-of-plenty,otago,manawatu-whanganui,northland"
  thecolab.category: "government"
  thecolab.source_owner: "Six New Zealand city and district councils"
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
  thecolab.source_url: "https://hamilton.govt.nz/do-it-online/report-it/make-a-noise-complaint/"
  thecolab.allowed_domains: "hamilton.govt.nz,www.tauranga.govt.nz,www.dunedin.govt.nz,www.pncc.govt.nz,www.wdc.govt.nz,www.horowhenua.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ council noise control

Look up one council's published phone contacts for general noise complaints,
service hours and selected follow-up wording. Full names such as
`"Whangārei District Council"` also work. Run from the skill folder.

```bash
python3 scripts/cli.py hamilton
python3 scripts/cli.py tauranga --json
python3 scripts/cli.py dunedin --json
python3 scripts/cli.py palmerston-north --json
python3 scripts/cli.py whangarei --json
python3 scripts/cli.py horowhenua --json
```

Include the source URL, council, page update date if supplied and UTC retrieval
time. Keep all contact labels and follow-up conditions together. Use NZ local
time (Pacific/Auckland). Distinguish a possible callback from a requirement.
Retain Hamilton's time window and other-household exception. Keep Tauranga's
two contacts separate and preserve its complaint and dispatch wording.

This is a read-only lookup. No reports, calls or forms. The excerpts cover
general noise complaints. They do not determine who handles a particular noise,
whether it is excessive, or when anyone will respond. Phone hours alone cannot
confirm current availability.

JSON returns one council in `results`. Read `contacts`, `service_hours` and
`follow_up` with `meta.warning`. `contact_count` counts verified telephone listings.
If `meta.partial` is true, report `skipped_count` and the contact labels in
`skipped`. Keep the published dispatch conditions with the remaining contact.
A null `latest_data` means the page update is unknown. A failed lookup exits
nonzero.

[Hamilton robots.txt](https://hamilton.govt.nz/robots.txt) sets a five-second
crawl delay. Wait at least five seconds between Hamilton requests. Search
and AI input are allowed, training and fine-tuning are prohibited
(`search=yes, ai-train=no, ai-input=yes`). Named bots and HTTP clients
including python-requests, Wget and Scrapy are disallowed sitewide.

Dunedin may block automated requests with a Cloudflare challenge or
HTTP 403, even on home connections. Treat the contact details as unknown.
See [source notes](references/source-notes.md).

## Terms and attribution

Credit the council, copyright and source. Keep quotes short.

- [Hamilton](https://hamilton.govt.nz/terms-of-use) and [Whangārei](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright)
  limit use to personal, informational, non-commercial purposes. Other copying requires permission.
- [Tauranga](https://www.tauranga.govt.nz/terms-of-use) limits use to personal,
  informational, non-commercial purposes. Reproduce accurately and avoid derogatory
  or misleading use. Republishing, framing or reformatting on another site requires permission.
- [Horowhenua](https://www.horowhenua.govt.nz/General-Pages/Disclaimer-and-Copyright)
  allows printing individual pages and downloading one copy for personal,
  non-commercial use. Reproduce accurately and avoid misleading or derogatory use.
- [Dunedin](https://www.dunedin.govt.nz/about-this-site) permits free use of
  council information with acknowledgement. Link directly without framing.
  Third-party material retains its own copyright.
- [Palmerston North](https://www.pncc.govt.nz/SiteInfo/TermsConditions) describes
  most council material as Creative Commons with written attribution. The page links
  the general Creative Commons site. Check the specific licence and exceptions,
  including third-party content and emblems, before reuse.

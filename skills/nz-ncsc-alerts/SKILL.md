---
name: nz-ncsc-alerts
description: "Cyber security alerts from New Zealand's National Cyber Security Centre (NCSC, which now includes CERT NZ): the newest alerts, whether one has been issued about a product or CVE such as Microsoft Teams, Cisco, Fortinet, Citrix or PHP, and one alert's summary, publication time and TLP marking. Covers vulnerability alerts, joint agency advisories and scam alerts back to 2022, searched by title. Use for 'any new cyber alerts in NZ' or 'has NCSC warned about SharePoint'. It does not check whether your systems are affected or give fix instructions, and does not cover financial scam warnings (use fma-nz)."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "National Cyber Security Centre (NCSC), Government Communications Security Bureau"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "30m"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.ncsc.govt.nz/alerts/"
  thecolab.allowed_domains: "www.ncsc.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NCSC cyber security alerts (NZ)

Alerts from New Zealand's [National Cyber Security Centre](https://www.ncsc.govt.nz/alerts/), newest first.

```bash
python3 skills/nz-ncsc-alerts/scripts/cli.py alerts --limit 5 --json
python3 skills/nz-ncsc-alerts/scripts/cli.py alerts --since 2026-12-01 --json
python3 skills/nz-ncsc-alerts/scripts/cli.py alerts --query "cisco" --limit 3 --json
python3 skills/nz-ncsc-alerts/scripts/cli.py alert https://www.ncsc.govt.nz/alerts/cve-2026-114938-affecting-openjdk/ --json
```

- `alerts`: title, date, category and link. `--query` needs every word to be in the title. `--category` is
  "vulnerability alerts", "joint agency advisories" or "scam alerts". Default 12, `more_available` says if there
  are more.
- `alert LINK`: one alert's introduction, publication time (New Zealand time), TLP marking and the CVE numbers
  on its page.

A search reads up to 10 pages with pauses and can take 25 seconds. Add `--since` when only recent alerts matter.

## Reading the answer

- **No match does not mean no risk.** Only titles are searched, and NCSC does not issue an alert for every
  flaw. Say what was searched (`searched`), and try the maker's name as well as the product's.
- This skill does not say whether someone's systems are affected or how to fix them. Give the link: the alert
  has the affected versions and what to do.
- `published` in the list is the date first shown. "UPDATED" in a title means NCSC changed the alert later.
- Keep the TLP marking if you pass an alert on. "Clear" means it may be shared with anyone.
- `partial: true` means some alerts or older pages were not read. See `meta.warnings`.
- Exit 4 means the site refused for now, often after many quick searches. Wait a minute before trying again.

For financial scam warnings use `fma-nz`. For how many incidents are reported use `nz-cyber-incidents`.

## Terms

[CC BY 4.0](https://www.ncsc.govt.nz/legal-privacy-and-copyright/), except images, logos and other parties'
material. Credit the NCSC and link the alert.

Source details and traps: `references/source-notes.md`. Code: `scripts/cli.py`.

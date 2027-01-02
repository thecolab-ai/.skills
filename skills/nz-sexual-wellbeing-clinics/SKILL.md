---
name: nz-sexual-wellbeing-clinics
description: "Look up Sexual Wellbeing Aotearoa (Family Planning New Zealand) clinic addresses, accessibility, regular hours, holiday hours and closure notices for personal use. No live open status, appointment availability, bookings or medical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Sexual Wellbeing Aotearoa Trust"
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
  thecolab.source_url: "https://sexualwellbeing.org.nz/find-a-clinic/"
  thecolab.allowed_domains: "sexualwellbeing.org.nz"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sexual Wellbeing Aotearoa clinic hours

Use the [clinic directory](https://sexualwellbeing.org.nz/find-a-clinic/)
for personal reference only. The [terms](https://sexualwellbeing.org.nz/terms-and-conditions/)
require written permission before using, sending or reproducing site
content in any other circumstances, including commercial use. Copyright
belongs to Sexual Wellbeing Aotearoa Trust. MIT covers the code.

Run from this directory. Omit `--clinic` to list clinic names and URLs.
Use the exact directory name with an optional “Clinic” suffix. Matching
ignores case, macrons and quotes and treats dashes like spaces.
“Wellington Clinic” selects the Wellington Central page.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --clinic Henderson
python3 scripts/cli.py --clinic "Lower Hutt" --json
```

- Give site and clinic alert summaries and their links before hours.
  A temporary closure can override the whole schedule. Read linked
  notices for details. Never infer that a clinic is open today.
- Keep the printed day, date and frequency intact. Both Open hours
  and Holiday hours can contain individual dates with no year. Times
  are local to the clinic (Pacific/Auckland). The schedule update date
  is unknown. Unlisted hours and holiday exceptions are unknown.
- Include the clinic address, source URL and UTC retrieval time.
  For access queries quote the published `meta.accessibility` information
  when available. Null means unknown. Alerts may override access details.
  Report `returned` versus `total` for the directory or schedule.
  If `partial`, name skipped entries and flag the gaps.
- No appointments, booking links, personal information or medical
  guidance. See the [disclaimer](https://sexualwellbeing.org.nz/disclaimer/)
  and [source notes](references/source-notes.md).

A directory with a published zero count succeeds. Blank regular or holiday hours make the schedule partial with an unknown total. Report which section is blank. If no hours can be verified, the command exits 6.

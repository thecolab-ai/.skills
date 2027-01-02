---
name: nz-healthcare-harm-events
description: "How many serious harm events (adverse events) were reported by New Zealand health services in the newest published year: totals for aged residential care (rest homes), Health New Zealand hospitals, private surgical hospitals, ambulance, primary care, hospice and home support, and counts of falls, pressure injuries, delayed diagnosis, infections and other types for aged care and Health New Zealand. From the Health Quality & Safety Commission. National totals only. Does not name facilities, give infection or hand-hygiene rates, cover ACC claims or complaints, or show a trend."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Health Quality and Safety Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.hqsc.govt.nz/resources/resource-library/202425-health-and-disability-sector-harm-adverse-events/"
  thecolab.allowed_domains: "www.hqsc.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ healthcare harm events

Reads the newest yearly summary of harm (adverse) events from Te Tāhū Hauora Health Quality & Safety Commission, such as
[2024/25](https://www.hqsc.govt.nz/resources/resource-library/202425-health-and-disability-sector-harm-adverse-events/).

```bash
python3 skills/nz-healthcare-harm-events/scripts/cli.py services --json
python3 skills/nz-healthcare-harm-events/scripts/cli.py categories --category falls --json
python3 skills/nz-healthcare-harm-events/scripts/cli.py categories --service "aged care" --json
python3 skills/nz-healthcare-harm-events/scripts/cli.py ethnicity --service "Health NZ" --json
```

- These are events reported as SAC 1 (death or severe loss of function) or SAC 2 (major loss of function). They are
  not all harm, not ACC claims and not findings of fault. Give `period_start` and `period_end`.
- `categories` and `ethnicity` exist only for aged residential care and Health New Zealand.
- **The Commission's Word file and PDF disagree on some types.** `agrees_with_pdf: true` means both give the number.
  Where they differ, `events` is null and both numbers are shown (`word_file_says`, `pdf_says`), and the answer is
  `partial`. Say that the source disagrees with itself. Do not pick one quietly.
- `agrees_with_pdf: null` means a newer file that nobody has compared yet. Say so.
- Do not describe a trend. Aged residential care began reporting directly on 1 July 2024, which raised the total.
- Do not rank services by safety. They differ in size, and more reports can mean better reporting.
- If `stale` or `edition_warning` is present, say so.

Exit codes: 2 bad question, 4 blocked, 5 site down, 6 file changed.

The Commission [allows free reproduction](https://www.hqsc.govt.nz/about-us/about-this-site/) of its material unless
otherwise stated. Preserve the source, copyright status and disclaimers. Respect authors’ moral rights. Reproduce
accurately and without misleading readers. Do not sell the material or use it to promote or endorse products or services.
The Commission gives no warranty of accuracy. See [source notes](references/source-notes.md).

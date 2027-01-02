---
name: hobart-emergency-relief
description: "Look up Hobart City Mission emergency food relief in southern Tasmania, Australia. Returns office hours, outreach appointments, mobile food van stops and published support FAQs. No live availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.place: "hobart"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Hobart City Mission"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.hobartcitymission.org.au/emergency-housing/emergencyrelief"
  thecolab.allowed_domains: "www.hobartcitymission.org.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hobart City Mission emergency relief locations

Use [Emergency Relief](https://www.hobartcitymission.org.au/emergency-housing/emergencyrelief) for the published southern Tasmania office, outreach and mobile van locations and regular times. Filter locally by place label, venue or street address. St and Rd match Street and Road. Omit the filter to see all listings.

```bash
python3 skills/hobart-emergency-relief/scripts/cli.py --json
python3 skills/hobart-emergency-relief/scripts/cli.py --place Moonah
python3 skills/hobart-emergency-relief/scripts/cli.py --place "Somerville Street" --json
python3 skills/hobart-emergency-relief/scripts/cli.py --place Oatlands --json
```

Include the full location entry with lunch closures or appointment requirements. Keep the food pack access note limited to the offices and van. Other assistance may require an appointment. The page supplies no anchor date for the fortnightly service. Do not infer the next visit, open-now status, holiday changes or what help will be available.

Times are local to Tasmania (Australia/Hobart with daylight saving). The schedule is undated. `meta` contains the source, UTC retrieval time, unfiltered and returned counts, paging flag, van description, contact, access notes, the Mission’s `faq` and its `contact_note` when available. Describe possible support as conditional. See [source notes](references/source-notes.md).

© Hobart City Mission. [Terms and conditions](https://www.hobartcitymission.org.au/terms-and-conditions) allow downloading extracts for personal reference. Acknowledge the Mission and identified contributors, keep downloaded copies unmodified and obtain a licence for commercial use. No form submission or booking.

Hobart City Mission robots.txt permits search, AI input and AI training.

Report `meta.skipped_count` and `meta.skipped` on a partial schedule. Missing van stops and listings with unreadable times are unknown. A blank van list leaves the fixed listings available. Changed headings, malformed lists, redirects and unsuccessful searches on a partial schedule exit 6.

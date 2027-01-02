---
name: adelaide-coopers-stadium
description: "Look up Coopers Stadium events and Adelaide United fixtures in South Australia, including event-day parking, gate and kick-off times as published for double-headers. No tickets, parking availability or live match scores."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.place: "adelaide"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Coopers Stadium"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.coopersstadium.com.au/events/"
  thecolab.allowed_domains: "www.coopersstadium.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Coopers Stadium

Read the [Adelaide venue calendar](https://www.coopersstadium.com.au/events/) from this directory with Python 3.10+ and Australia/Adelaide zone data.

```bash
python3 scripts/cli.py --find Wellington --json
python3 scripts/cli.py --date 2027-05-01
python3 scripts/cli.py --schedule adelaide-united-v-wellington-phoenix-5 --json
```

With no filter, list all event cards. Choose one of a case-insensitive title substring, an Adelaide calendar date or an exact slug from the current listing. For title searches, `vs` and `versus` match `v`, and `women’s` matches `Women`. You may omit the home side’s gender in an Adelaide United pairing. When both clubs list Men & Women together, search for either pairing, for example `Adelaide United Women vs Melbourne Victory Women`. Events can disappear or remain after their date. A missing match only describes readable cards on this page.

For a double-header, give the running times from the schedule. The card gives only the first start. Use `event_details` for explicitly stated playing order. Title order can differ. Preserve the venue's labels, flag conflicting times and leave unlabelled halves unattributed. Parking and gate opening times are approximate. All times are local to Adelaide (ACDT or ACST). Quote the event URL, event date and retrieval time in UTC. The schedule includes the page modification timestamp, while the calendar update date is unknown. Report listed and returned counts, and name any skipped cards if partial.

No open licence or commercial reuse grant identified on the [venue site](https://www.coopersstadium.com.au/events/). Check permission before reuse. [Conditions of entry](https://www.coopersstadium.com.au/conditions-of-entry/) cover venue attendance. See [source notes](references/source-notes.md).

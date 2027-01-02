---
name: nz-pub-quiz
description: "Find New Zealand pub quiz nights by region, weekday, venue or suburb in the Believe It Or Not directory, including listed start times and frequency notes. No booking or confirmation for a particular date."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Believe It Or Not (Sky Network Television)"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.believeitornot.co.nz/findaquiz.html"
  thecolab.allowed_domains: "www.believeitornot.co.nz,static.sky.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand pub quiz nights

Look up one region in the [Believe It Or Not directory](https://www.believeitornot.co.nz/findaquiz.html).
Run from the repository root.

```bash
python3 skills/nz-pub-quiz/scripts/cli.py --regions
python3 skills/nz-pub-quiz/scripts/cli.py --region Auckland --day Wednesday --search Pukekohe
python3 skills/nz-pub-quiz/scripts/cli.py --region Otago --search Cromwell --json
python3 skills/nz-pub-quiz/scripts/cli.py --region Wellington --day Thursday --search Pipitea
python3 skills/nz-pub-quiz/scripts/cli.py --region Whanganui --day Tue --search Whanganui
```

Choose the exact region or one part of a slash-separated name. If several
regions match, each listing includes its original region. Christchurch
and Canterbury are separate lists. Whanganui and Wanganui both select the
combined Manawatu/Wanganui/Central North Island list. Add `--search Whanganui`
to narrow it to town matches. Use a full weekday or its first three letters
and any part of a venue, suburb or address. Matching ignores case, macrons,
quote styles and dash variants. Omit both filters to read the regional list.

Quote the full schedule in local NZ time (Pacific/Auckland), including any
seasonal, monthly or fortnightly wording. A day filter matches any day named
in that text. Specific dates, holiday exceptions, booking availability,
current operation and update dates are unknown. This directory covers only
the provider's listings. Return the source link and UTC retrieval time.
If two regions give different schedules for the same venue, report both with
their regions. Keep any source spelling warnings with the affected listings.

Use `--json` for `results` and `meta`. Each listing counts once even if it
names several days. The listed count includes damaged rows. Report the
`skipped_count` and `skipped` details alongside any verified matches. Each
file is unpaged and has no independent total. Invalid or unmatched searches
exit 2, access and network failures 4 or 5, unreadable or changed files 6. An
empty array at the linked regional URL means no quizzes listed there.
For a combined search, report verified matches from populated files with
the warning naming any unverified regions. A miss with missing coverage exits 6.
Report failures as unknown.

© Sky Network Television. The directory links to [Sky terms of use](https://www.sky.co.nz/terms-of-use),
which displayed a landing page at verification. No open licence or commercial
reuse permission was confirmed. Check permission before reuse. See
[source notes](references/source-notes.md).

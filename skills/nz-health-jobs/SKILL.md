---
name: nz-health-jobs
description: "Search Health New Zealand Te Whatu Ora careers vacancies by title, job type, job reference and listed location. Get expertise, posted and closing dates and official links. No applications, pay estimates or confirmed availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Health New Zealand | Te Whatu Ora"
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
  thecolab.source_url: "https://jobs.tewhatuora.govt.nz/jobtools/jncustomsearch.searchResults?in_organid=19739&in_jobDate=All"
  thecolab.allowed_domains: "jobs.tewhatuora.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Health New Zealand job advertisements

Search the [Health NZ careers portal](https://jobs.tewhatuora.govt.nz/jobtools/jncustomsearch.searchResults?in_organid=19739&in_jobDate=All)
for job ads, reference numbers and dates. Run from this skill folder.

```bash
python3 scripts/cli.py --title radiologist
python3 scripts/cli.py --title nurse --location Auckland --job-type part-time --json
python3 scripts/cli.py --page 2 --json
```

- Combine title, job type and location substrings with a whole `--reference`.
  Matching ignores case, macrons and quotes and treats dashes as spaces.
  References prefer the exact spelling ignoring case, then use the broader
  comparison. Leading and trailing dashes remain significant. Location
  searches the location, island, region and district fields. Multi-area listings
  can omit a region or district (null). The portal may give a broad location
  only. A reference can appear on multiple distinct ads. The `expertise` list
  contains available labels in feed order and can be incomplete or empty.
- The full feed is checked before local filtering. Results are ordered by
  posting date, newest first, then descending link. Report returned, total
  matches and page of pages. Request `next_page` with the same filters until
  null for more. Only a complete single-page result has `paging_complete` true. Each
  request reads a new snapshot so the order can change.
- When `partial` is true, report `skipped_count` and identify the skipped ads
  from `skipped` (feed position, reference and title where available).
  `feed_total` includes them. Match counts and pages cover verified rows only.
  A filter miss or unavailable page with skipped ads exits 6. Repeated links
  with conflicting details cause all copies of that link to be skipped.
- Use the ad URL, feed URL, UTC retrieval time and published dates. Dates
  assume Pacific/Auckland. `latest_data` is the latest verified posting before
  filtering. No feed update time or reliable closing hour is supplied. Past dates
  are flagged. Distant closing dates such as 2099 may be placeholders.
  Availability is unknown. No applications, alerts or sign-in.
- An intact feed with a matching zero count exits 0. Vacancies remain unknown. Exit 2 means invalid input or no local match, 4 blocked or rate limited, 5 network
  failure and 6 incomplete or changed data. Never infer no vacancies on error.

The portal links to [Copyright and Legal & Privacy](https://careers.tewhatuora.govt.nz/privacy/).
That page returned HTTP 403 during verification. Terms and commercial reuse
permission remain unknown. Check with Health NZ before reuse. No job ad text
is bundled. See [source notes](references/source-notes.md).

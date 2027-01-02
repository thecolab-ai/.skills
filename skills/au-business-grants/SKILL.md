---
name: au-business-grants
description: "Australian business grants and support programs including state programs. Find business.gov.au pages by URL keywords, then read published status, dates, benefits and intended audience. Excludes eligibility decisions, applications and live availability checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Commonwealth of Australia"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://business.gov.au/grants-and-programs"
  thecolab.allowed_domains: "business.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian business grants and programs

Find program pages in the [business.gov.au sitemap](https://business.gov.au/sitemap.xml) and read one grant summary at a time. This covers state and national programs, including closed ones. For federal opportunities by GO ID use GrantConnect.

```bash
python3 skills/au-business-grants/scripts/cli.py --keywords energy --limit 2 --json
python3 skills/au-business-grants/scripts/cli.py --keywords energy --limit 2 --offset 2 --json
python3 skills/au-business-grants/scripts/cli.py --program energy-performance-services-grant-nsw
python3 skills/au-business-grants/scripts/cli.py --program 26ten-workplace-and-get-ready-grants-tas --json
```

- Search matches all whole words in the final URL segment, ignoring order and case. Use ASCII letters, numbers, spaces and hyphens. It excludes subpages and does not search page text. Results are URL matches only. Status and eligibility are unknown.
- Count matching URLs and report the offset, page length and total. Follow `meta.next_offset` until null with the same keywords. The default limit is 10 (1–50). Report each last-modified timestamp with its published offset. Search `latest_data` is the latest program modification across the sitemap.
- Pass a result's `program` to read a grant page. Quote the published status **with** its application notes. Different rounds can close separately and funds may run out early. Never infer live availability or eligibility. Include the audience and support as published. Amounts retain the source's currency and limits. Use calendar dates as given and leave any missing deadline time or zone unknown.
- For details report the page metadata date, source URL and UTC retrieval time. A page may be old. Invalid input or no match exits 2, access and network failures exit 4 or 5, stale sitemap or unsupported layout exits 6. Umbrella and other pages without a standard grant panel can appear in searches.

Attribute material as **© Commonwealth of Australia 2020**. [Copyright terms](https://business.gov.au/legal-notices/copyright) specify CC BY 3.0 Australia except the Coat of Arms, logos and third-party material. Image and trade mark restrictions apply. The CLI extracts text and removes duplicate mobile dates and countdowns. See the [disclaimer](https://business.gov.au/legal-notices/disclaimer) and [source notes](references/source-notes.md).

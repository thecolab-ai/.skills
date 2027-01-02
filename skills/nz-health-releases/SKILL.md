---
name: nz-health-releases
description: "Find what New Zealand's Ministry of Health (Manatū Hauora) has published: news releases, reports, Official Information Act (OIA) responses, Cabinet papers and the monthly lists of briefings and advice sent to health ministers. Use to ask what the Ministry released lately on a topic such as aged care, vaping or mental health, to find an older release, to get a page's dates and PDF links, or to see which briefings a minister received in a month and which titles were withheld. Not for Health New Zealand (Te Whatu Ora), Medsafe or Pharmac publications, other departments, open consultations, or the text inside PDFs."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Ministry of Health"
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
  thecolab.source_url: "https://www.health.govt.nz/information-releases"
  thecolab.allowed_domains: "www.health.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Ministry of Health releases

Reads the Ministry's [information releases](https://www.health.govt.nz/information-releases), its two
[news feeds](https://www.health.govt.nz/about-this-site/news-feeds), its sitemap and single pages.

```bash
python3 skills/nz-health-releases/scripts/cli.py recent --json
python3 skills/nz-health-releases/scripts/cli.py recent peptides --json
python3 skills/nz-health-releases/scripts/cli.py search aged care --kind releases --limit 10 --json
python3 skills/nz-health-releases/scripts/cli.py show /information-releases/asbestos-in-sand-products --json
python3 skills/nz-health-releases/scripts/cli.py advice --month 2026-04 --minister health cancer --json
python3 skills/nz-health-releases/scripts/cli.py registers --minister Costello --year 2026 --json
```

Pick the command:

- **`recent`**: the newest 10 news items, 10 publications and 15 information releases. `meta.windows` says how
  far back each goes. Matching uses the full description supplied by the feed or listing.
  The displayed summary can end before the matching words. No match means "not in the newest items", so try `search` next.
- **`search`**: every page on the site, matched on the words in its web address. Addresses are cut short and
  leave out macrons, so try fewer or shorter words. `last_modified` is not the publication date: use `show`.
  Page through with `--offset` and `meta.next_offset`.
- **`show`**: one page's publication, update and OIA response dates, summary and documents.
- **`advice`**: briefings sent to ministers in one month. `--minister` takes `health`, `mental-health` or a surname.
  Extra words filter titles. `registers` lists the months that exist (from February 2023).

Read the answers this way:

- `withheld: true` keeps the Ministry's wording, such as "Withheld under s9(2)(f)(iv)". Report these: a topic
  search cannot see them. An empty `documents` list means the briefing was listed but not released there.
- `meta.full_list: false` means the month's page has no table (common before 2026). Only released documents are
  shown, and the full list is in the PDF marked `is_list_of_all_advice`.
- `meta.no_register` names ministers with no register for that month. Say so: May 2026 has none for the Minister of
  Health, for example. An error for a month with no register does not mean no advice was sent.
- In `show`, an empty `documents` list means no file is held on the Ministry's site. The report may be in `other_sites`.
- `published` and `updated` are NZ calendar dates. `feed_date` is the feed's own date and can be weeks earlier.
- If `partial` is true, name what is in `skipped_records`.
- Give links rather than copying documents. Do not state what a PDF says without opening it.

Exit codes: 2 bad question or no such page, 4 blocked, 5 site down, 6 page or feed changed.

Content is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise specified
([copyright page](https://www.health.govt.nz/about-this-site/copyright)). Third-party material, images and
logos are excluded. Credit the Ministry of Health. See [source notes](references/source-notes.md).

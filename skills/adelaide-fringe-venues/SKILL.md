---
name: adelaide-fringe-venues
description: "Find Adelaide Fringe venues in South Australia by URL keywords and read published wheelchair access, entrances, parking, drop-off and toilet notes. Excludes individual performance spaces, access guarantees, tickets and bookings."
license: MIT
compatibility: "Requires Python 3.10+ with Australia/Adelaide timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.place: "adelaide"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Adelaide Fringe"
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
  thecolab.source_url: "https://adelaidefringe.com.au/fringetix/venues"
  thecolab.allowed_domains: "adelaidefringe.com.au,frg-assets-production.s3.ap-southeast-2.amazonaws.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Adelaide Fringe venue access

Use the [Fringe venue directory](https://adelaidefringe.com.au/fringetix/venues)
for published building access details. Run from this skill folder.

```bash
python3 scripts/cli.py --search "grace emily"
python3 scripts/cli.py --search "St Peter’s Cathedral"
python3 scripts/cli.py --venue grace-emily-hotel
python3 scripts/cli.py --venue findon-hotel --json
```

- Search checks all words as case-insensitive substrings of the URL slug
  in one [sitemap](https://adelaidefringe.com.au/sitemap.xml). Use the
  returned slug for details. A possessive like Peter’s also matches
  `peter-s`. Page modification dates, including the newest
  match in `latest_data`, do not establish when access was checked.
  The sitemap may omit venues or contain older listings.
- Details show the venue name, published address, festival dates in
  Australia/Adelaide and written access sections. When `partial` is true,
  report the unknowns in `warning`. A null address or a topic listed in
  `missing_headings` means the information is unknown.
  Photo and video entries are counted separately. Quote any relevant
  `photo_descriptions` as publisher-supplied image descriptions. A photo
  can have no description. `paging_complete` for
  venues covers the access notes only. Show lists can span multiple pages.
  Always report the full wording alongside any icon. A tick can accompany
  a negative statement. Never turn icons into yes/no flags.
- For both modes report `skipped_count` and the affected URLs or headings
  in `skipped`. A miss with rejected entries is inconclusive (exit 6).
- **Access can differ in an individual performance space.** Keep that
  caveat. The register gives no inspection date, event-specific assurance
  or live facility status. Use the source page for photos and show links.
- Credit Adelaide Fringe with the source URL and UTC retrieval time.
  © Adelaide Fringe. No open licence or commercial reuse grant found.
  [Terms](https://adelaidefringe.com.au/terms-conditions-and-privacy-policy)
  restrict automated reproduction or monitoring of streamed events.
  This skill only reads public venue listings.

See [source notes](references/source-notes.md).

A sitemap without venue links exits 6. A filter miss on a populated index exits 2.

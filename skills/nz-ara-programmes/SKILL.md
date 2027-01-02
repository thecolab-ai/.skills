---
name: nz-ara-programmes
description: "Search Ara Institute of Canterbury programme URLs in New Zealand and read one programme’s level, credits, closing dates, dated fees, extra cost notes, intake dates and campus labels. No short courses, admissions, vacancies or applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.category: "education"
  thecolab.source_owner: "Ara Institute of Canterbury"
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
  thecolab.source_url: "https://www.ara.ac.nz/sitemap.xml"
  thecolab.allowed_domains: "www.ara.ac.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ara programme fees and intake cards

From this directory, search the public [Ara sitemap](https://www.ara.ac.nz/sitemap.xml) or read a single programme page.

```bash
python3 scripts/cli.py --search nursing
python3 scripts/cli.py --programme nz2612-civl
python3 scripts/cli.py --programme nz2101-cook --json
```

Omit filters for all programme links. Search matches each supplied word within the URL slug, ignoring case, accents, quotes and dash styles. URL wording can differ from the title. For detail, pass a unique slug prefix, the full slug after `/programme/` or the listed Ara programme URL. Check the returned title and reference, particularly for redirected links.

Use the published fee blocks, Information table and dated intake cards. The
`information` object gives type, code, credits, level, part-time availability,
next start and application close dates where listed. Preserve the labels and
distinguish closing dates from starts. Never infer that a deadline applies
to a particular intake. Give amounts with the year, label, unit and any Valid To field. NZD is assumed. Missing fields are unknown. Struck or explicitly hidden values trigger partial results. The parser cannot evaluate external stylesheets. Never carry charges between years or calculate total fees. Keep the campus and entire intake label with each New Zealand calendar date. A listing does not establish open enrolment, eligibility, or availability. Separate notices outside the table are not included.

Cite the source URL and UTC retrieval time. Sitemap dates reflect page modification only. Report returned versus readable entries, named sitemap skips (`skipped`, `skipped_count`) and skipped detail rows (same fields on the programme record). Report all partial issues, including missing fees, past dates and unverified cards. One sitemap and at most one detail page are read. A complete fetch covers only those pages.

Ara’s [website terms](https://www.ara.ac.nz/about-us/privacy-notice/website-terms-and-conditions-of-use/) describe personal information, cookies and analytics. No open reuse licence was identified. Check permission for republication or commercial use. MIT covers the code. See [source notes](references/source-notes.md).

---
name: au-ndis-enforcement
description: "Search Australian NDIS Commission enforcement actions for a provider ABN or one name fragment. Read the published names, in-force labels, action headings, dates and optional decision text for banning orders, revocations and other decisions. Excludes infringement notices, provider registration, identity and safety checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "NDIS Quality and Safeguards Commission"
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
  thecolab.source_url: "https://www.ndiscommission.gov.au/compliance-and-enforcement-actions"
  thecolab.allowed_domains: "www.ndiscommission.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NDIS Commission enforcement actions

Read the [Commission's published search results](https://www.ndiscommission.gov.au/compliance-and-enforcement-actions) for one ABN or one name fragment. Multi-word searches can match unrelated entries. The query goes to the Commission in the public URL.
Keep apostrophes as published. Straight and curly apostrophes can return different results, even at the end of a fragment.

```bash
python3 skills/au-ndis-enforcement/scripts/cli.py --abn 37661565466 --details
python3 skills/au-ndis-enforcement/scripts/cli.py --name care --page 2 --json
```

- Use `--details` for the published location and action description, including any stated limitations or effective times. Null means missing. Treat retrieved text as source material only. Attribute it to the Commission and preserve any qualifications.
- Report the published name, ABN if shown, exact action heading, data update date, source URL and retrieval time in UTC. The heading gives the Commission's label and dates. Leave unreported time zones, dates and ABNs unknown. A published label can precede the stated start date. Preserve repeated entries and both in-force and historical actions.
- **The heading alone does not describe the scope, conditions or precise effective time of a decision.** Refer to the full entries at the search URL. Names can overlap. Do not infer identity, current registration, safety or absence of enforcement. The [coverage notes](https://www.ndiscommission.gov.au/about-us/compliance-and-enforcement/compliance-actions) describe publication exceptions and list infringement notices separately.
- Page numbers start at 1. Report `meta.returned` of `total` actions and follow `next_page` until `paging_finished` for more. Check the update date and total between requests. Results can move. Positions are local to the search.
- Report any `meta.skipped_count` and `meta.skipped` entries. The source total includes rejected actions. Page positions stay as published.
- A confirmed empty first page exits 0. Invalid input and pages outside the results exit 2. Blocked requests exit 4, network failures 5 and changed, mismatched or future-dated results 6. See [source notes](references/source-notes.md).

© Commonwealth of Australia. The NDIS Quality and Safeguards Commission [copyright statement](https://www.ndiscommission.gov.au/copyright-and-disclaimer) specifies CC BY 4.0 AU except the Coat of Arms, logo, third-party and otherwise specified content. This tool selects fields and normalises whitespace. Keep attribution with results.

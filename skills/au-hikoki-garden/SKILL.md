---
name: au-hikoki-garden
description: "Look up HiKOKI Australia cordless outdoor power equipment model numbers and specifications for garden tools, including mower deck width, trimmer cutting swath and tool weights where listed. No price, stock or compatibility checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "HiKOKI Power Tools Australia"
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
  thecolab.source_url: "https://hikokipowertools.com.au/ope/cordless/"
  thecolab.allowed_domains: "hikokipowertools.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# HiKOKI Australia cordless garden tools

Read the outdoor power equipment category. For the Specifications table
copy a model code including its suffix. Quote codes with parentheses.
Spaces, dashes and typographic quotes are tolerated. A compact code like
`CG36DBH4Z` can match `CG36DB(H4Z)`. Use the printed code in the answer.

```bash
python3 skills/au-hikoki-garden/scripts/cli.py
python3 skills/au-hikoki-garden/scripts/cli.py ML3653DAHZZ
python3 skills/au-hikoki-garden/scripts/cli.py 'CG36DB(H4Z)' --json
```

With `--json`, read `results` and `meta` together. Cite the source URL
and UTC retrieval time. Product pages give no specification date. Preserve
each row of `specifications` in order with the printed units, qualifiers
and footnotes. Weight may be skin only, include a battery or have no
stated basis. Keep kit and tool model suffixes distinct.

A row contains the printed cells. An explicit spanning label repeats.
A blank first cell stays null. Keep those rows with their surrounding
context. A one-cell row is a heading or note. Null specifications mean
unknown. Report `partial`, any `warning`, `skipped_listings` and
`skipped_specifications`. A broken row span makes the whole table uncertain.
The heading's `package` and explicit `includes` list are separate from
specifications. Missing lists are unknown. Battery slots alone do not
establish which batteries come in the box.
One blower page has named a different model above its table.

This covers a single category page. Counts are for the unfiltered listing
and the returned models. No price, availability, compatibility, safety
assessment or recall lookup. Use the manufacturer page for full details.

© Koki Holdings Co., Ltd. All rights reserved. The Australian
[Terms of Use](https://hikokipowertools.com.au/policy/terms-of-use/)
point to the [privacy policy](https://hikokipowertools.com.au/policy/privacy-policy/).
No open licence or commercial reuse grant found.
See [source notes](references/source-notes.md).

An empty category grid is unverifiable and exits 6. A filter miss on a populated list exits 2.

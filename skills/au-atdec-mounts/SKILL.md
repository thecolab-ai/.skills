---
name: au-atdec-mounts
description: "Browse Atdec Australia desk, wall and floor mounts by catalogue page for model names, colours where listed, tax-inclusive AUD prices and product links. No load or compatibility advice, stock or configured quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "retail"
  thecolab.source_owner: "Atdec Pty Ltd"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://atdec.com.au/desk-mounts/"
  thecolab.allowed_domains: "atdec.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Atdec Australia mount prices

Choose `desk`, `wall` or `floor` for one unfiltered page. Include the
colour when the model label gives one. Prices can differ by finish.

```bash
python3 skills/au-atdec-mounts/scripts/cli.py desk
python3 skills/au-atdec-mounts/scripts/cli.py desk --page 9 --json
python3 skills/au-atdec-mounts/scripts/cli.py floor --page 2 --json
```

Check `meta.next_page` until null for the full category. Allow at least 10
seconds between requests per [robots.txt](https://atdec.com.au/robots.txt).
The skill avoids disallowed filter paths. Page counts and ordering can
change between calls. Report page, total, number returned and any partial
coverage with skipped model labels and one-based positions. All cards
sharing a product URL on that page are withheld. A final page alone
covers only that page.

Use the source link and UTC retrieval timestamp. The catalogue gives no
revision or price-effective date. Prices are tax-inclusive AUD from the
listing. A product may require an option selection. Stock, freight and
configured totals are unknown. No checkout, fit checks or load ratings.

[Atdec purchasing](https://atdec.com.au/support/buy/) confirms AUD.
[Atdec copyright](https://atdec.com.au/copyright) allows viewing,
downloading and printing for evaluation, specification, purchase,
installation or support and sharing page links. Without written
permission do not republish, edit or rewrite content, restate
specifications, capacities, compatibility or warranty terms, or imply
affiliation. See [source notes](references/source-notes.md).

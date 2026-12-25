---
name: nz-school-uniform-co
description: "Find school uniform items, size and colour options, NZD prices including GST and online availability by school at The School Uniform Co. in New Zealand. No school uniform rules, physical stock or delivery estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "retail"
  thecolab.source_owner: "The School Uniform Co."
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
  thecolab.source_url: "https://www.schooluniform.co.nz/pages/shop"
  thecolab.allowed_domains: "www.schooluniform.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The School Uniform Co.

Find a school on the [shop directory](https://www.schooluniform.co.nz/pages/shop)
and read its collection. Run from this skill directory.

```sh
python3 scripts/cli.py
python3 scripts/cli.py riverhead --item polo --size 10 --json
python3 scripts/cli.py wesley --item polo --size 04
```

With no arguments, list the schools and links. Otherwise supply a unique
school name fragment. Filter that collection with an optional item title
substring or exact Size label, ignoring case. Preserve leading zeros.
A size filter excludes items without a Size option.

Report the selected school, whole product title including year levels,
options, NZD price including GST, online availability flag and variant link.
Include the collection link and UTC retrieval time. The directory and prices
are undated. Variant feed timestamps can refresh on access and are null when absent.
Collection membership can include accessories. It establishes no school
requirements. Store stock, dispatch times and checkout prices are unknown.

Totals cover the school directory or all variants in the selected collection
before filtering. The feed must match the unpaged collection's displayed
products. A collection exits 0 with no results only when the page shows "Sorry, there are
no products in this collection" and the feed is empty too. Invalid or ambiguous
inputs and filters with no match in a populated collection exit 2, blocked
access 4, network failures 5 and changed or incomplete data 6.

## Terms

[Terms of service](https://www.schooluniform.co.nz/policies/terms-of-service)
give NZD prices including GST for garments and freight. The School Uniform
Company reserves all rights. No open licence or commercial reuse grant
identified. Check permission for reuse. MIT covers the code.
See [source notes](references/source-notes.md).

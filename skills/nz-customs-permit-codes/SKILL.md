---
name: nz-customs-permit-codes
description: "Look up the permit and declaration codes that New Zealand Customs publishes for restricted imports and exports: which code (such as MUD, NEW, BEF, HOE, WIN, NCD) goes in which entry field for used machinery, beef, wine, kiwifruit, timber, chemicals or hazardous waste, who approves the goods, and what a code means. Does not decide whether a shipment needs a permit, issue permits, or cover tariff codes, supplier codes or MPI import health standards."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "New Zealand Customs Service"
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
  thecolab.source_url: "https://www.customs.govt.nz/business/import/import-prohibited-and-restricted-imports/permits-to-import-alerts"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Customs permit codes

Reads two Customs pages for people who prepare import and export entries:
[Permits to import alerts](https://www.customs.govt.nz/business/import/import-prohibited-and-restricted-imports/permits-to-import-alerts)
and [Clear prohibited and restricted goods for export](https://www.customs.govt.nz/business/export/clear-your-exports/clear-prohibited-and-restricted-goods-for-export).
Run from this skill's folder. Python 3.10+, no key.

```bash
python3 scripts/cli.py search "used machinery" --json
python3 scripts/cli.py search kiwifruit --direction export
python3 scripts/cli.py code NCW
python3 scripts/cli.py topics --direction import
```

- `search WORDS` returns each topic that has all the words in its name or text.
- `code CODE` finds the topics that tell you to enter a three-letter code.
- `topics` lists each included topic with its codes. `--direction import` or `export` limits any command to one page.

## Reading the answer

- Give the whole `text`, not only the code. The conditions decide which code applies, and some topics
  ask for a copy of an approval and have no code.
- Import and export rules differ. Always say which `direction` an answer is for.
- `codes[].field` is the entry field that the page names. If it is null, the page does not name one.
- The text is Customs' own, including its slips. For example, the import page gives OZO and NOZ for
  the same description of ozone-depleting goods. Tell the person to check with Customs in such a case.
- Quote `page_updated`. The import page dates from November 2023, and the skill warns when a page is
  over two years old. Topics have no dates of their own.
- No match does not mean that no permit is needed. Do not say whether a shipment needs a permit.
- If `meta.partial` is true, a page or topic could not be read. `meta.skipped` names it.

The export topics "Pounamu (greenstone)" and "Protected New Zealand objects" concern cultural
material and are left out. `meta.omitted` names them when they match. Send the person to the Customs page.

## Terms

[CC BY 4.0](https://www.customs.govt.nz/about-us/about-this-website/copyright), credit the New Zealand Customs
Service. The pages are general information, not legal advice.

Page details are in `references/source-notes.md`. Checks: `scripts/test_contract.py` (offline) and
`scripts/smoke_test.py` (live).

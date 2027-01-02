---
name: nz-fta-origin-evidence
description: "Look up what New Zealand Customs publishes about proof of origin and claiming preference under a free trade agreement (India, EU, UK, China, CPTPP, RCEP, AANZFTA, UAE and others): certificate of origin, self-declaration, statement on origin, certifying bodies and annex links. Also reads the product-specific rule of origin for an HS code under the NZ-EU FTA and CPTPP. No tariff rates, eligibility verdicts or legal advice."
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
  thecolab.source_url: "https://www.customs.govt.nz/information-releases-and-legislation/legislation/international-agreements/free-trade-agreements"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ free trade agreement origin evidence

Reads the [Customs free trade agreement pages](https://www.customs.govt.nz/information-releases-and-legislation/legislation/international-agreements/free-trade-agreements)
and two rule annexes that Customs hosts. Run from this skill's folder. Python 3.10+, no key.

```bash
python3 scripts/cli.py agreements
python3 scripts/cli.py evidence india
python3 scripts/cli.py evidence eu --about "statement on origin" --json
python3 scripts/cli.py rules eu 0810.50 --json
python3 scripts/cli.py rules cptpp 0307.49
```

## Commands

- `agreements` lists every agreement on the Customs page with the name to use.
- `evidence AGREEMENT` returns the sections of that agreement's page about origin, preference,
  declarations and certificates, word for word, with their links. `--about WORDS` keeps only sections
  containing those words. `--all` returns the whole page. Certifying bodies are named only. Their
  contact details stay on the page.
- `rules AGREEMENT HS_CODE` returns the matching rows of the product-specific rule annex. It covers
  `eu` (Annex 3-B) and `cptpp` (Annex 3-D 2022, plus textile Annex 4-A 2022 for the chapters that it
  covers). Codes longer than 6 digits are cut to 6. A 4-digit heading can match several rows.

## Reading the answer

- Quote the heading with the text. Export and import guidance differ, and the headings say which
  side a section is about. A template link does not mean that self-declaration is open: on the
  India page Customs says that it is not available yet.
- Alternatives in a rule are on separate lines and normally joined by `or`. Give all of them, with
  `goods` (which goods a part is for), `notes` and `footnotes`. `[1]` or `†` in the text marks a footnote.
- An empty `rules` answer means that no row covers the code. It does not mean that no rule applies.
- Several pages are old and still describe an agreement as not yet in force. `meta.note` warns when
  Customs last updated a page over two years ago. Do not take an agreement's current status from this skill.
- `meta.latest_data` is the page's own "Page updated" time (New Zealand time), or the date that the
  annex was certified. `retrieved_at` is UTC.
- Never decide whether goods qualify. For tariff rates use another source.

Links to `mfat.govt.nz` are for a person to open. Do not fetch them automatically.

## Terms

Customs material is [CC BY 4.0](https://www.customs.govt.nz/about-us/about-this-website/copyright),
except third-party material. Credit the New Zealand Customs Service. The
[terms of use](https://www.customs.govt.nz/about-us/about-this-website/terms-of-use) say that the site is not legal advice.

Page and annex details are in `references/source-notes.md`. Checks: `scripts/test_contract.py` (offline)
and `scripts/smoke_test.py` (live).

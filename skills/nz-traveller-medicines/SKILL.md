---
name: nz-traveller-medicines
description: "Show what New Zealand Customs says about bringing medicine into New Zealand when you travel: prescription tablets, controlled drugs such as strong painkillers or ADHD medicine, pseudoephedrine cold and flu medicine, and traditional or herbal medicine. Gives the published wording on what to declare, how many months' supply, original packaging and the prescription or doctor's letter to carry. Not for whether a named drug is a controlled drug, medicines sent by post, taking medicine to other countries, or duty-free limits."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "travel"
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
  thecolab.source_url: "https://www.customs.govt.nz/travel-to-and-from-new-zealand/prohibited-and-restricted-items"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bringing medicines into New Zealand

Reads the Medicines section of Customs' "What you can and can't bring" page.

```bash
python3 skills/nz-traveller-medicines/scripts/cli.py rules
python3 skills/nz-traveller-medicines/scripts/cli.py rules controlled --json
python3 skills/nz-traveller-medicines/scripts/cli.py rules pseudoephedrine
python3 skills/nz-traveller-medicines/scripts/cli.py rules traditional
```

| Topic | What comes back |
|---|---|
| none | Every part of the Medicines section |
| `prescription` | Prescription medicines and when to declare them |
| `controlled` | Controlled drugs |
| `pseudoephedrine` | Pseudoephedrine, with the controlled drugs part it refers to |
| `traditional` | The parts elsewhere on the page that name traditional or herbal medicines |

## Reading the answer

- Each result has `heading`, the headings it sits `under`, `text` and `links`. Give the text
  as published. Indented list items are conditions of the line above them, so keep "any of
  the following", "either" and "both" with their lists.
- The amounts differ by part: months of supply for prescription medicine obtained overseas
  are not the amounts for controlled drugs.
- Apart from medicines containing pseudoephedrine, which it says are controlled drugs, the
  page does not list which medicines are. Do not classify any other named medicine or say
  that a traveller may bring it. Give the published rule and the link to the Ministry of
  Health or Medsafe page.
- `page_updated` is the date printed on the page and `sitemap_modified` is when the site
  says the page last changed (UTC). `latest_data` is the later of the two, as a New Zealand
  date. The page covers other goods too, so a change may not concern medicines.
- If a part cannot be found the command fails. Do not answer from memory in its place.

See `references/source-notes.md` for how the page is read.

## Terms

Customs publishes this under the [Creative Commons Attribution 4.0 licence](https://creativecommons.org/licenses/by/4.0/):
[copyright](https://www.customs.govt.nz/about-us/about-this-website/copyright) and
[terms of use](https://www.customs.govt.nz/about-us/about-this-website/terms-of-use).
Keep this attribution: "This work is based on/includes New Zealand Customs data which is
licensed by New Zealand Customs Service for re-use under the Creative Commons Attribution
4.0 International licence." Logos and third-party material are not covered. Customs says
the site is general information, not legal advice, and may change without notice.

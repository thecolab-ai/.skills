---
name: nz-sanctions
description: "Check a company, bank, person, ship or product code against New Zealand's Russia Sanctions Register, published by MFAT. Use for \"is this supplier on the NZ sanctions list\", \"is this ship sanctioned\", \"can this HS code be exported to Russia or Belarus\" or \"what exemptions have been granted\". Returns the register's entry, the measures and the register date. No match is not clearance. Does not cover United Nations or Iran sanctions, terrorist designations, other countries' lists or who owns a company, and gives no legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Ministry of Foreign Affairs and Trade"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.mfat.govt.nz/en/countries-and-regions/europe/ukraine/russian-invasion-of-ukraine/sanctions/russia-sanctions-register"
  thecolab.allowed_domains: "www.mfat.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ sanctions

Name, ship and product-code lookups on the Russia Sanctions Register.

## Commands

```bash
python3 skills/nz-sanctions/scripts/cli.py search "Almaz-Antey"
python3 skills/nz-sanctions/scripts/cli.py search "Mikhail Fridman" --type person --json
python3 skills/nz-sanctions/scripts/cli.py search 9288693
python3 skills/nz-sanctions/scripts/cli.py goods 8471.30 --json
python3 skills/nz-sanctions/scripts/cli.py goods wine
python3 skills/nz-sanctions/scripts/cli.py exemptions
python3 skills/nz-sanctions/scripts/cli.py status
```

- `search` covers organisations, people and ships. `--type organisation|person|ship` narrows it. Seven digits means an
  IMO ship number.
- `goods` takes one HS code with 4, 6, 8 or 10 digits (keep the leading zero; a check letter after 10 digits is fine), a
  code pasted as the register prints it, or words from the goods description. Input with a digit in it that cannot be
  read as a code is refused, never reported as no match.
- The first call downloads about 21 MB. The parsed register is then kept for up to 24 hours in the user's cache folder,
  and dropped as soon as MFAT's page shows a new date.

## Answering

- **Always give the register date** (`meta.register_updated`).
- **"No match" is not clearance.** Repeat `meta.note`. Owners, subsidiaries and other sanctions lists are not checked.
- **Read `match` on every result.** `exact name or alias` is the closest. `similar spelling` may be somebody else.
- **For a person, show the identifying details and say that a name match alone does not prove it is the same person.**
  Compare date of birth, citizenship and description. `dd/mm/1985` means only the year is published.
- `measures` shows what each entry is subject to: an asset freeze and a ship ban are different things. A measure that is
  missing was left blank on the register.
- For goods, `covers part of this code` means only some goods under that heading are caught. `may cover` means the
  register excludes some codes from that measure and this answer cannot settle it: say it is conditional. Repeat
  `condition` when shown, and give the published description. A 35% tariff on all Russian imports over NZ$1000 shows
  with every search.
- A word search finds only MFAT's own wording. It is not a full list of measures on those goods; look up the code for that.
- `bans_on_unnamed_ships` lists classes of ship banned without being named, such as Russian military ships.
- Do not say a deal is legal or safe. Point to the
  [Russia Sanctions Regulations 2022](https://www.legislation.govt.nz/regulation/public/2022/0074/latest/whole.html),
  which are the law, and to MFAT.

## Not covered

United Nations and Iran sanctions, designated terrorists (NZ Police), export controls on military goods, and other
countries' sanctions. For codes and duty rates use `customs-tariff-nz`.

## Terms

[CC BY 4.0](https://www.mfat.govt.nz/en/copyright), credit the Ministry of Foreign Affairs and Trade. robots.txt allows
the page and the file.

## Resources

- `scripts/cli.py`, `scripts/register.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` — sheets, matching and traps

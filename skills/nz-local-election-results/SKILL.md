---
name: nz-local-election-results
description: "Look up final local election results for Greater Wellington Regional Council (2022, 2025 and the 2026 Wairarapa by-election) and Palmerston North City Council (2021 by-election, 2022 and 2025). Gives who stood, who was elected, affiliation, first-preference and final STV votes, quotas, blank and informal votes, and the Māori ward or constituency poll, and links to candidates' donation and expense returns. Use for who won the Palmerston North mayoralty, how many votes a regional council candidate got, who was elected for Porirua-Tawa, or where a candidate's expense return is. Covers these two councils only, not Wellington City, Hutt, Porirua, Kāpiti or any other council, and not who holds the seat today. For Parliament use elections-nz."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington,manawatu-whanganui"
  thecolab.category: "government"
  thecolab.source_owner: "Greater Wellington Regional Council and Palmerston North City Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.gw.govt.nz/your-council/elections/"
  thecolab.allowed_domains: "www.gw.govt.nz,www.pncc.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Local election results

Final results and candidate return links from two councils' own pages and result papers. No key or login.

```bash
python3 skills/nz-local-election-results/scripts/cli.py elections
python3 skills/nz-local-election-results/scripts/cli.py results --election gw-2025 --contest Porirua
python3 skills/nz-local-election-results/scripts/cli.py results --election pncc-2025 --contest Mayor --json
python3 skills/nz-local-election-results/scripts/cli.py results --election gw-2026-wairarapa
python3 skills/nz-local-election-results/scripts/cli.py results --election pncc-2025 --candidate johnson
python3 skills/nz-local-election-results/scripts/cli.py returns --election gw-2026-wairarapa
python3 skills/nz-local-election-results/scripts/cli.py returns --election pncc-2025 --candidate johnson
```

| Election | What it is | Votes |
|---|---|---|
| `gw-2026-wairarapa` | Greater Wellington, Wairarapa by-election 2026 | names and status only |
| `gw-2025`, `gw-2022` | Greater Wellington regional council | yes |
| `pncc-2025` | Palmerston North mayor, wards and Māori wards poll | yes |
| `pncc-2022` | Palmerston North mayor and general ward | no first-count votes |
| `pncc-2021` | Palmerston North city-wide by-election | yes |

`returns` also takes `pncc-2019`. `--contest` and `--candidate` need every word, and ignore macrons and word order. An unknown contest is an error that lists the real ones.

## Reading the votes

These councils use single transferable voting (STV), so there are two vote figures.

- `first_count_votes` are first preferences. Use these for "how many people put this person first".
- `votes_when_decided` are what the person held at count `decided_at_count`, when they were elected or excluded, after votes had moved between candidates. **Do not rank or compare candidates by them**, and do not call them the votes someone received without saying so.
- A person with fewer first preferences can be elected ahead of one with more. That is not an error.
- `quota_first_count` and `quota_last_count` are the votes needed at the first and last count. The quota falls as votes run out of preferences.
- `null` means the figure is unavailable. Check the notes for missing reports. It is not zero. An unopposed contest has no votes: `unopposed` is true.

`latest_data` is the date of the declaration or result file. Results are as declared then. Members can resign and by-elections follow, so do not use this for who is on the council now.

`voting_documents` counts papers returned. Turnout as a percentage is not given; see `results_page`.

## Returns

`returns` gives titles, publication dates where the council shows them, and links. It never opens the files, which candidates filled in and which can hold donors' names, addresses and signatures. Do not copy those out. No match does not show that a candidate failed to file.

`complete: false` means a file, a row or a newer election could not be read; `note` says which.

Both councils publish under CC BY 4.0 unless marked otherwise, with third-party material excluded: [Greater Wellington terms](https://www.gw.govt.nz/your-council/legal/), [Palmerston North terms](https://www.pncc.govt.nz/SiteInfo/TermsConditions). Credit the council. Layouts and checks are in `references/source-notes.md`. Tests are `scripts/test_contract.py` and `scripts/smoke_test.py`.

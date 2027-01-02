---
name: nz-tourism-sentiment
description: "Find out what New Zealanders think of tourism, by the region they live in: whether tourism benefits New Zealand or their own region, whether domestic and international visitors help or harm community life, culture, the economy and the environment, and whether residents get a say. Survey percentages from MBIE's twice-yearly Tourism Sentiment Survey, from 2026. Use for \"do Otago residents think tourism is good for their region\", \"what do locals think of overseas visitors' effect on the environment\" or \"social licence for tourism\". Does not cover visitor numbers, spending, visitor satisfaction, single towns, or measured environmental effects."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Ministry of Business, Innovation and Employment"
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
  thecolab.source_url: "https://teic.mbie.govt.nz/teiccategories/datareleases/tss/"
  thecolab.allowed_domains: "teic.mbie.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ tourism sentiment

What people who live in New Zealand say about tourism, for the country and 16 regions.

## Commands

```bash
python3 skills/nz-tourism-sentiment/scripts/cli.py benefits Otago
python3 skills/nz-tourism-sentiment/scripts/cli.py benefits Otago --to new-zealand --visitors all --json
python3 skills/nz-tourism-sentiment/scripts/cli.py impacts "West Coast" --topic environment --visitors international
python3 skills/nz-tourism-sentiment/scripts/cli.py impacts --topic community --all-waves --json
python3 skills/nz-tourism-sentiment/scripts/cli.py engagement Canterbury
```

- With no region the answer is for all New Zealand. `all` lists every region.
- `benefits --to region` (the default) asks about people's own region; `--to new-zealand` asks about the country.
- `--visitors`: `domestic`, `international` or, for `benefits` only, `all` tourism.
- `impacts --topic`: `community`, `culture`, `economy` or `environment`. The question is always about impacts on New Zealand
  as a whole, even in a regional answer.
- `--wave YYYY-MM` picks a survey round and `--all-waves` shows them all.

## Answering

- **Say whose opinion it is and about what**: "46% of Otago residents said international tourism had a positive impact on
  community life in New Zealand", not "tourism's impact on Otago is positive".
- **Name the wave and state the question.** The national benefits question combines the published heading and question. Treat it as a paraphrase. Summer waves are dated 31 March and winter waves 30 September.
- Keep "agree" and "strongly agree" separate, or say that you added them.
- These are perceptions, not measured effects. Regional samples are small, so treat small gaps and changes with care.

## Not covered

- Towns and districts such as Queenstown: only the 16 regions are published.
- Visitor numbers: `nz-visitor-volumes`. What overseas visitors spend: `nz-international-visitor-survey`.

## Terms

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), stated in each data file. Credit MBIE and the Tourism Sentiment Survey.

## Resources

- `scripts/cli.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` — files, question wording and traps

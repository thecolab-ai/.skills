---
name: nz-gambling-support
description: "Find free gambling help in New Zealand: counselling and support services for problem gambling (pokies, TAB, online betting) by region, with phone, free text number, email, address, hours, and whether the listing mentions phone, video, face-to-face, text or live chat support. Covers the services Health New Zealand funds, as listed on Safer Gambling Aotearoa, including the 24/7 Gambling Helpline, PGF Services, Mapu Maia and Asian Family Services. Not for appointment availability or booking, treatment advice, gambling venues or pokie statistics, or other addictions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Health New Zealand | Te Whatu Ora"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.safergambling.org.nz/api/services/list"
  thecolab.allowed_domains: "www.safergambling.org.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ gambling support

Free gambling harm services on [Safer Gambling Aotearoa](https://www.safergambling.org.nz/taking-action/services-near-you).
The page says every listed service is contracted by Health New Zealand to give free, confidential support to people who
gamble and to their whānau and friends.

## Commands

```bash
python3 skills/nz-gambling-support/scripts/cli.py services --region Auckland --json
python3 skills/nz-gambling-support/scripts/cli.py services --region Auckland --mentions video --json
python3 skills/nz-gambling-support/scripts/cli.py services --search Palmerston --json
python3 skills/nz-gambling-support/scripts/cli.py regions --json
```

- `services` lists services. `--region` takes a name from `regions`, or one part of it ("Taupo", "Wairarapa").
  `--search` finds words in the name, address and other text. `--mentions` is `phone`, `video`, `face-to-face`, `text`,
  `chat` or `email`.
- `regions` lists the 13 regions with their number of services.

An unknown region exits `2` and lists the regions. No match for `--search` is a normal empty answer.

## Reading the answer

- For a town, start with its region. `--search` finds only listings that name the town, so it misses the national services.
- National services (Gambling Helpline, PGF Services, Mapu Maia, Asian Family Services) are listed once in each region, and
  the details can differ by region. Use the listing for the person's region.
- `--mentions` matches the listing's own words. `meta.not_mentioned` names the region's other services: their listing does
  not say, which is not the same as "not offered".
- `email` and `phone` mean support by that channel, and a helpline counts as phone. Every listing has contact numbers in `contacts` either way.
- `meta.notes` says when a service's text number differs between regions. Give the phone number too.
- The source gives no dates for its listings, so say that hours and numbers should be confirmed with the service.
- Someone in distress now: give the Gambling Helpline from the answer, listed as 24/7. In an emergency, call 111.

Do not infer appointment availability or recommend a treatment.

## Source and terms

Each answer has `meta.source_url` and the retrieval time in UTC and New Zealand time. The site states no reuse licence, so
credit Safer Gambling Aotearoa (Health New Zealand) and quote only what is needed.
`meta.partial` is true when a listing could not be read, and `meta.skipped` names it. Exit codes: `4` blocked, `5` source
unavailable, `6` source changed. See `references/source-notes.md`. Check with `scripts/smoke_test.py`.

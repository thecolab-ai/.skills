---
name: nz-on-screen-rentals
description: "Search the NZ On Screen NZOS+ rental catalogue for New Zealand and Australia by film title or genre. Read displayed dollar prices, years, running times and film links. No streaming, purchases or checkout guarantees."
license: MIT
metadata:
  thecolab.country: "nz,au"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "NZ On Screen (Digital Media Trust)"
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
  thecolab.source_url: "https://www.nzonscreen.com/nzos-all-titles/"
  thecolab.allowed_domains: "www.nzonscreen.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ On Screen rental films

Use Python 3.10+ and network access from the skill folder. For personal
and educational non-commercial use only.

```bash
python3 scripts/cli.py --title "Into the Void"
python3 scripts/cli.py --genre "NZ History" --title "He Toki Huna" --json
python3 scripts/cli.py --genre maori --json
```

Search [NZOS+ all rental titles](https://www.nzonscreen.com/nzos-all-titles/)
by title fragment and exact genre label, ignoring case and macrons.
Omit both filters to list all cards. The catalogue covers New Zealand
and Australia. It excludes most free content and does not verify playback
rights or whether a particular account can rent a film.

Cite NZ On Screen, film link, catalogue URL and UTC retrieval time.
Use the film year, runtime and genre labels as displayed. Keep the
displayed dollar amount. The catalogue does not specify a currency
code or price update date. No assumption of NZD, AUD or a checkout price.
A title without a rental amount may have only an excerpt. Never infer
free viewing. No playback, downloads, sign-in or purchases.

`total` counts all cards before filters. If `partial` is true, report the
skipped count, card positions in `skipped`, corresponding `skipped_titles`
(null if unreadable) and any missing fields in `unknown`.
Blank groups are flagged as partial. A filter miss on a complete list exits 2.
A catalogue without any verifiable cards exits 6. A damaged page
or a miss with skipped cards or missing coverage in a populated catalogue exits 6.

Digital Media Trust’s [website terms](https://www.nzonscreen.com/nz-on-screen-nzos-ts-cs-feb-2026/)
restrict the site to personal and educational non-commercial use.
[NZOS+ rental terms](https://www.nzonscreen.com/tv-terms-and-conditions/)
limit rentals to personal non-commercial use. Respect the rights of
the trust and content owners. No media or descriptions are bundled.

See [source notes](references/source-notes.md). `scripts/provenance.py`
supplies metadata. `scripts/test_contract.py` runs offline and
`scripts/smoke_test.py` checks the live catalogue.

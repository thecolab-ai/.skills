---
name: au-skybus-fares
description: "Look up Australian SkyBus airport bus fares for Melbourne, Avalon, Hobart and Launceston by express service, ticket and destination. Read one-way and return AUD prices including family, child and senior conditions. Excludes airport staff fares, availability, timetables and purchases."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "vic,tas"
  thecolab.category: "transport"
  thecolab.source_owner: "SkyBus"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.skybus.com.au/fares/"
  thecolab.allowed_domains: "www.skybus.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# SkyBus airport bus fares

Run from the skill folder. Each lookup reads one service page linked from the [SkyBus fare index](https://www.skybus.com.au/fares/).

```bash
python3 scripts/cli.py melbourne-city --ticket Adult
python3 scripts/cli.py peninsula --destination "Frankston Station" --ticket Senior --json
python3 scripts/cli.py hobart --ticket Adult --json
```

- Choose `melbourne-city`, `sunshine`, `hobart`, `launceston`, `avalon-city`, `eastern` or `peninsula`. Only the last three have a destination selector. Omit filters to list all published rows for that service.
- Use a ticket label with or without a final asterisk. `Family` finds both family sizes. Launceston also accepts `2 Adults` for `Adult 2`. Destinations match exact names first, then whole words identifying one zone, such as `Frankston`. Case, accents, quotes and dash styles are ignored. Unknown or ambiguous names exit 2.
- Report the full ticket price in Australian dollars. The return column covers the whole round trip. A 10 trip price covers the pack. Null means no return amount listed. Keep table headings separate, including onboard contactless tickets, and include the ticket description and applicable page notes.
- Destination names follow the selector. The printed zone heading can differ, particularly for Frankston. Show both. Peninsula senior card wording differs between the table and page notes. Quote neither as a definitive eligibility rule.
- The tables are undated. Give the UTC retrieval time and source link. Currency of prices is unknown. This excludes availability, airport employee prices, ticket purchases and schedules.
- On Eastern and Launceston, a Child lookup can return just the published conditions under `Fare information` with both prices null. Report that the price is unlisted. Never interpret a missing amount as free.
- Include any partial warning, skipped count and skipped ticket details. If a partial page cannot verify a matching fare, the command exits 6.

[Terms of use](https://www.skybus.com.au/terms-of-use/) apply. Copyright SkyBus, no open licence stated. SkyBus disclaims reliance on website information and prohibits ticket reproduction. Check reuse rights before redistributing. [Robots](https://www.skybus.com.au/robots.txt) lists no restriction on these fare paths.

See [source notes](references/source-notes.md). The CLI uses `scripts/provenance.py`. The offline contract and live checks are in `scripts/test_contract.py` and `scripts/smoke_test.py`.

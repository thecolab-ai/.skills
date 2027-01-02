---
name: nz-air-chathams
description: "Check New Zealand Air Chathams baggage allowances by fare, hand luggage, infant items, excess and bulky bag fees for mainland and Chatham Island flights. No quote, booking or dangerous goods guidance."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Air Chathams"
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
  thecolab.source_url: "https://www.airchathams.co.nz/book-and-manage/baggage"
  thecolab.allowed_domains: "www.airchathams.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Air Chathams baggage

Use the [baggage page](https://www.airchathams.co.nz/book-and-manage/baggage) for fare inclusions and published fee wording.

```sh
python3 scripts/cli.py allowances
python3 scripts/cli.py fees --json
```

- Both commands include the overview of Thrifty, Saver and Full Economy. `allowances` adds infant and hand baggage. `fees` adds extra pieces by route and bulky items. Preserve all paragraphs including qualifications about payload.
- If `meta.skipped_count` is positive, name the missing sections in `meta.skipped`. Treat their terms as unknown, especially where a route exception or other qualification could be missing.
- Keep the route, purchase channel, unit and fare together. General network charges and repeated Thrifty wording conflict with the Chatham Island amounts. The page uses both a weight and a strict less-than limit for carry-on, and different infant age boundaries. Report the alternatives. No single price or eligibility follows from this lookup.
- Units are kilograms, centimetres and dollar amounts as printed. The [flight terms](https://www.airchathams.co.nz/air-chathams-terms-and-conditions) use NZD for fares unless specified, but the baggage page gives no currency code for extras.
- Coverage is partial. The three selected text panels are on one page. No image content, prohibited items, operational status, booking or payment. The page has no effective date. Current validity is unknown. Retrieval is UTC.

Air Chathams retains copyright per the [site footer](https://www.airchathams.co.nz/book-and-manage/baggage). The flight terms cover carriage. No open licence or commercial reuse grant was identified. Link to the original and check permissions for reuse.

See [source notes](references/source-notes.md). JSON uses `scripts/provenance.py`. Check offline with `scripts/test_contract.py` and live with `scripts/smoke_test.py`.

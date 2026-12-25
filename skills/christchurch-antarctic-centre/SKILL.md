---
name: christchurch-antarctic-centre
description: "Look up International Antarctic Centre ticket prices, child and family terms, visit durations and regular hours near Christchurch Airport in New Zealand. Covers general admission and the Antarctic Guided Tour. No bookings, memberships or live availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "travel"
  thecolab.source_owner: "International Antarctic Centre"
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
  thecolab.source_url: "https://www.iceberg.co.nz/general-admission/"
  thecolab.allowed_domains: "www.iceberg.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch Antarctic Centre

From this directory, fetch the [general admission tickets](https://www.iceberg.co.nz/general-admission/),
[Antarctic Guided Tour](https://www.iceberg.co.nz/antarctic-guided-tours/) and
[booking terms](https://www.iceberg.co.nz/terms-and-conditions/).

```bash
python3 scripts/cli.py --json
```

Omit `--json` for text. Report NZD prices with each ticket's conditions,
paying adult and supervision rules. Keep the extra child price with the
family pass. The guided price includes admission. Preserve the under-16
suitability note and distinguish tour length from suggested total visit time.
Include the Christmas Day exception with regular Pacific/Auckland hours.

Check `partial` and name any `skipped` tickets. Include the relevant source
URLs, UTC retrieval time, `page_edits` and warning. Page edits give no price
effective date. This lookup omits offers, passes, refunds, booking, real-time
status and activity-specific restrictions.

The Centre’s terms cover bookings and visitor conduct. They prohibit
commercial or fundraising activity on site without prior written permission.
No open licence or commercial data reuse grant found. Check rights before
republication. See [source notes](references/source-notes.md).

JSON uses `scripts/provenance.py`. Check with `scripts/test_contract.py`
offline and `scripts/smoke_test.py` live.

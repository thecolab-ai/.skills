---
name: nz-freeview-status
description: "Check Freeview New Zealand network status for UHF television, satellite, streaming and the EPG. Returns the posted labels and service notices for private reference. No address-level reception check, live testing or programme listings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Freeview Limited"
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
  thecolab.source_url: "https://freeviewnz.tv/network-status/"
  thecolab.allowed_domains: "freeviewnz.tv"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Freeview New Zealand network status

Read the [Freeview status page](https://freeviewnz.tv/network-status/) for private reference from the skill folder.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --service streaming --json
python3 scripts/cli.py --service epg
```

Omit the filter for the full single-page board. Choose `uhf`, `satellite`,
`streaming` or `epg` (electronic programme guide) for one service.

- Keep each posted label with its notices. Preserve device, channel and
  area exceptions, resolved incidents and any dates exactly as shown.
  The notices can describe past events. No page update time is supplied,
  so `latest_data` is null. Do not infer a year or time zone for a notice.
- Give the source link and UTC retrieval time. The page cannot confirm
  current reception at a particular address, or diagnose a fault.
- `meta.total` covers the service tabs and `returned` counts verified
  matches. For partial results name the skipped services as unknown.
  See [source notes](references/source-notes.md).

© Freeview Limited. The [Terms of Use](https://freeviewnz.tv/terms/)
allow private use and printing individual pages for private use. They
prohibit distribution or making the content public. Do not republish or
use commercially without permission. No programme listings are read.

If a notice area is empty but both service labels agree, retain the posted
label as a partial result even when every notice area is empty. Report
reception as unknown. Missing or conflicting panels for a requested
service and a board without verified labels exit 6.

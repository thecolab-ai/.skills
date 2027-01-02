---
name: auckland-arts-festival
description: "Find Auckland Arts Festival 2027 shows in New Zealand by NZSL interpretation, relaxed performance, audio description, audio-based or very visual programme, wheelchair access, hearing loop, touch tours, captions, Braille, pre-show information, free label, title or venue. Returns show date ranges and links, no individual session guarantees or ticket availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Auckland Festival Trust"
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
  thecolab.source_url: "https://www.aaf.co.nz/whats-on"
  thecolab.allowed_domains: "www.aaf.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Te Ahurei Toi o Tāmaki Auckland Arts Festival

Find shows in the [2027 programme](https://www.aaf.co.nz/whats-on) and
[accessible showlists](https://www.aaf.co.nz/accessibility). A listed show
may have only one accessible session. Always include the event link and
explain that the dates span the **whole show run**. Some days within the
range have no performances.

```bash
python3 skills/auckland-arts-festival/scripts/cli.py --access nzsl
python3 skills/auckland-arts-festival/scripts/cli.py --free --search Whanau --json
python3 skills/auckland-arts-festival/scripts/cli.py --access relaxed --search Coil --json
```

- Choose one festival showlist with `--access`. Use `nzsl` for NZSL interpreted,
  `relaxed` for relaxed performances, `visual` for very visual shows,
  `audio-described` for audio description or `audio-based` for the separate
  audio-based showlist. Other choices are `wheelchair`, `hearing-loop`,
  `touch-tours`, `caption` (closed captioning), `braille` (Braille and large
  print) and `pre-show` (information available). Omit for the main index.
  Access lists can include extra Te Reo Māori versions with distinct links.
  Count listings only within the selected page.
- Combine with `--free` for either Free or FREE EVENT and `--search` for a title
  or venue substring ignoring case and accents. An absent free label leaves
  price unknown. Other price tags can have conditions. A local filter miss on a populated selection is an error.
- Dates are local to Auckland. Each row flags past ranges. Metadata gives
  the edition year, UTC retrieval time, source URL, number listed on the
  selected page and matches after local filtering. Update date unknown.

The [festival terms](https://www.aaf.co.nz/terms-and-conditions) allow changes
to shows and prices without notice. No open reuse licence was identified.
See [source notes](references/source-notes.md).

A verified empty index exits 0. A filter miss exits 2 on a complete index.
Report skipped show links and count on partial pages. A miss there exits 6.

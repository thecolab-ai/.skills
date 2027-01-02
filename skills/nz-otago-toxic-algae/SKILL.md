---
name: nz-otago-toxic-algae
description: "List the toxic algae (cyanobacteria) warnings Otago Regional Council currently posts for lakes, dams, lagoons and river stretches, such as Lake Waihola, Butchers Dam or the Fraser River, with the date each was issued or updated. Also lists the council's known hotspots separately. Use for dog walking, swimming or stock water questions in Otago. A place that is not listed is not an all-clear. No lab results, E. coli or swim-spot grades, warning history, or areas outside Otago."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Otago Regional Council"
  thecolab.source_type: "official"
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
  thecolab.source_url: "https://www.orc.govt.nz/environment/water-care/toxic-algae-warnings"
  thecolab.allowed_domains: "www.orc.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Otago toxic algae warnings

Warnings on [Otago Regional Council's toxic algae page](https://www.orc.govt.nz/environment/water-care/toxic-algae-warnings).

## Commands

Run from this directory. Both commands accept `--json`.

```bash
python3 scripts/cli.py warnings
python3 scripts/cli.py warnings --place Alexandra --json
python3 scripts/cli.py hotspots --json
```

- `warnings` lists every warning posted now. `--place` matches part of the location text.
- `hotspots` lists rivers and lakes where the council says toxic algae is known to occur. These are
  not current warnings, so never mix the two lists.

## Answering

- Give the full location, because a warning can cover only one stretch of a river, and the date it was
  issued or updated.
- No match is not an all-clear. The council says toxic algae may be at places that are not listed and
  that conditions change quickly. Say so every time.
- Pass on the council's advice in `council_statements` and link to the page, which also covers symptoms
  in people and animals. Do not say a place is safe.
- If `issued_or_updated` is `null`, quote `date_as_published`. If `partial` is true, name the skipped rows.
- For swimming spot grades use `lawa-nz`.

## Terms

© Otago Regional Council. The [terms](https://www.orc.govt.nz/privacy-and-tscs) allow personal, informational
and not-for-profit use, with a prominent acknowledgement of the council's copyright.

See [source notes](references/source-notes.md) for how the page is read.

---
name: biosecurity-nz
description: "Look up New Zealand biosecurity information: whether an organism is regulated, unwanted or notifiable; marine and freshwater controlled areas and their rules for boats and gear (gold clam, caulerpa, didymo, Bonamia, Undaria); import requirements for a commodity; and MPI's active responses. Use for questions such as is this pest notifiable, what are the rules for taking my boat out of the Waikato River, or what do I need to import apples. Gives official wording and links, not clearance decisions, and does not cover pesticide products or regional pest plans on land."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Ministry for Primary Industries"
  thecolab.source_type: "mixed"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://onzpr.mpi.govt.nz"
  thecolab.allowed_domains: "catalogue.data.govt.nz,onzpr.mpi.govt.nz,pierpestregister.mpi.govt.nz,piersearch.mpi.govt.nz,services2.arcgis.com,www.mpi.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Biosecurity NZ

## Goal

Query keyless New Zealand biosecurity sources through a small deterministic CLI, with explicit blocked states when MPI/ONZPR/PIER pages are protected by Incapsula.

## Use This When

- A user asks whether an organism is regulated, unwanted, or notifiable in New Zealand.
- A user needs ONZPR pest names, synonyms, organism type, regulatory status, HSNO status, country freedom, or detail-page links.
- A user needs PIER import commodity requirement candidates and official requirement links.
- A user needs current MPI biosecurity response page links, or source metadata from data.govt.nz.

Do not use this for personalised import advice or legal clearance decisions. Return source URLs and tell the user to verify against MPI's official pages.

## CLI

```bash
python3 skills/biosecurity-nz/scripts/cli.py pest search --query "fruit fly" --json
python3 skills/biosecurity-nz/scripts/cli.py pest get 111 --json
python3 skills/biosecurity-nz/scripts/cli.py notifiable --limit 10 --json
python3 skills/biosecurity-nz/scripts/cli.py import-requirements --commodity Apple --country Japan --json
python3 skills/biosecurity-nz/scripts/cli.py responses --json
python3 skills/biosecurity-nz/scripts/cli.py restrictions --species "gold clam" --json
python3 skills/biosecurity-nz/scripts/cli.py restrictions --point=-37.80,175.29 --json
python3 skills/biosecurity-nz/scripts/cli.py sources --json
```

Commands:

- `pest search --query TEXT [--limit N] [--json]` - search ONZPR records through `pest-api.php?method=GetTableDataAjax`.
- `pest get PEST_ID [--json]` - fetch an ONZPR detail page and return parsed status/taxonomy/source links.
- `notifiable [--limit N] [--json]` - list notifiable ONZPR records.
- `import-requirements --commodity NAME [--country NAME] [--commodity-type-id ID] [--json]` - resolve PIER commodity types, result rows, country lists, and requirement pages where available.
- `responses [--json]` - parse MPI's active biosecurity response index when accessible; otherwise return `status: blocked`.
- `restrictions [--species NAME] [--environment marine|freshwater] [--point LAT,LON --radius-km N] [--json]` - marine and freshwater controlled areas, their rules, start dates and notices, from MPI's open map layer. Works when MPI's web pages are blocked.
- `sources [--json]` / `datasets [--json]` - return CKAN metadata and source endpoint notes.

## Using `restrictions`

- **Give the layer's date and link the notice.** MPI last edited this layer on 4 July 2025 (checked 22 December 2026), so newer notices may be missing. `meta.latest_data` and a `STALE` warning say so.
- **Never say no restriction applies.** `status: none_listed` means only that this layer has no matching area.
- `rules` is MPI's summary; the notice is the legal text. `is_exemption_area` marks places where a wider rule is relaxed, so read it with the surrounding area.
- It covers water pests only. Regional council rules and rāhui may also apply. It does not replace `responses`.
- MPI states no reuse licence for this layer.

## Resources

- CLI: `scripts/cli.py`
- Smoke test: `scripts/smoke_test.py`
- Source notes and caveats: `references/api-notes.md`

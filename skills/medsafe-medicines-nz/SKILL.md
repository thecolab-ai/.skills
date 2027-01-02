---
name: medsafe-medicines-nz
description: "Check whether a medicine is approved in New Zealand, whether it is prescription, restricted or pharmacy-only, who sells it, and get links to its official data sheet or consumer leaflet (CMI), by brand or active ingredient, from Medsafe. Returns links and metadata, never leaflet text or doses, and is not medical advice. Not for recalls, funding, side effects or interactions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Medsafe"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.medsafe.govt.nz/DbSearch/"
  thecolab.allowed_domains: "www.medsafe.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Medsafe Medicines NZ

Look up medicines in Medsafe's product database and get links to their official documents.
**This is what Medsafe publishes, not medical advice.** Do not tell anyone to start, stop or change a medicine because
of it. Send them to their pharmacist, doctor or Healthline (0800 611 116).

## Commands

```bash
# products by active ingredient or brand, with approval status
python3 scripts/cli.py search "olanzapine" --json
python3 scripts/cli.py search "olanzapine" --status "Consent given" --json
# links to consumer leaflets (cmi) or data sheets for health professionals (datasheet)
python3 scripts/cli.py leaflets "zypine" --type cmi --json
python3 scripts/cli.py leaflets "paracetamol" --sponsor "AFT" --json
# one product, using the ID from search
python3 scripts/cli.py product 7502 --json
```

`search` and `leaflets` take `--limit N` (1–1000, default 50). Without `--json` the CLI prints readable text.
A broad `leaflets` search such as "paracetamol" can take about 35 seconds.

## Read the status

Always give the status with the product. Medsafe's meanings, shortened:

| Status | Meaning |
|---|---|
| Consent given | Approved, and marketed or available on request |
| Provisional consent | Provisionally approved under section 23 of the Medicines Act |
| Not available | Approved, but the company says it doesn't supply it |
| Approval lapsed | Consent lapsed, expired or was ended by the company |
| Revoked, Consent refused, Consent suspended, Never approved, Pending | Not currently approved |

`references/source-notes.md` has the rest. Results put current approvals first.

## Read the coverage before you answer

- `meta.coverage.complete` is true only when every match was read and returned. It is false for an empty result.
- `leaflets` reports Medsafe's own total as `source_total` and how many were `read`. A note starting `PARTIAL` means some are missing.
- **No match does not mean a medicine is unapproved or unsafe.** Check the spelling and the New Zealand name.
- No leaflet does not mean no approval: many approved medicines have none.
- Medsafe does not say when its database was last updated. Each product has its own approval and status dates.

## Limits

- Link to leaflets. Do not copy or summarise them, and do not quote doses or indications.
- Strengths identify a product. They are not dosing information.
- Approval is not funding and not stock on a shelf. Funding: `pharmac-schedule-nz`. Recalls: `medsafe-recalls-nz`.

## Reuse terms

Crown copyright. Medsafe allows non-commercial reuse (personal, academic or clinical) if its website is acknowledged as
the source. **Commercial use needs Medsafe's written permission.** Data sheets and consumer leaflets belong to the
sponsor, who must agree to any commercial use. See https://www.medsafe.govt.nz/other/siteinfo.asp

## Resources

- `scripts/cli.py` — canonical command entrypoint
- `scripts/test_contract.py` — contract audit and offline tests
- `scripts/smoke_test.py` — parser fixtures and bounded live probes
- `references/source-notes.md` — endpoints, status meanings and source traps

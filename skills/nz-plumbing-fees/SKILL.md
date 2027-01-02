---
name: nz-plumbing-fees
description: "Look up NZ plumber, gasfitter and drainlayer fees for registration, practising licence renewal, levies, exams, exemptions and self-certification. Published PGDB tables and conditions only. No personalised totals or eligibility decisions."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Plumbers, Gasfitters and Drainlayers Board"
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
  thecolab.source_url: "https://www.pgdb.co.nz/for-industry/apply-for-registration/fees"
  thecolab.allowed_domains: "www.pgdb.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ plumbing, gasfitting and drainlaying fees

Read the [PGDB schedule](https://www.pgdb.co.nz/for-industry/apply-for-registration/fees)
with Python 3.10+ and internet access from this folder.

```bash
python3 scripts/cli.py --section renewal
python3 scripts/cli.py --section other --json
```

Omit the filter for all sections. Choose `registration` for first registration
and the combined example, `renewal` for annual licences, levy components,
licence counts and card charges, `other` for trainees, exemptions, overseas
assessments, examinations and other licences, or `endorsement` for
self-certification and audit levies. The full schedule, registration and
renewal results also include the Board's payment and levy notes when available.
Keep examination payee footnotes with the corresponding fees.

Cite the Board, source URL, NZ effective date and UTC retrieval time.
Report partial results and skipped rows. Keep the table headings and
surrounding notes with any amount. Amounts are NZD. Quote GST inclusion
only where marked. Keep initial fees separate from full cost recovery,
which has no final figure listed. Use only the Board's printed totals.
Do not infer what a specific person owes or whether they qualify.

The [Board website](https://www.pgdb.co.nz/) credits the Plumbers,
Gasfitters and Drainlayers Board. No open reuse licence found on the
schedule. Check permission for reuse, including commercial use.
See [source notes](references/source-notes.md).

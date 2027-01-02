---
name: {{SKILL_NAME}}
description: "{{DESCRIPTION}}"
license: MIT
compatibility: "Requires Python 3.10+"
metadata:
  thecolab.country: "{{COUNTRY}}"
  thecolab.region: "{{REGION}}"
{{PLACE}}  thecolab.category: "{{CATEGORY}}"
  thecolab.source_owner: "{{SOURCE_OWNER}}"
  thecolab.source_type: "{{SOURCE_TYPE}}"
  thecolab.auth: "{{AUTH}}"
  thecolab.access_mode: "{{ACCESS_MODE}}"
  thecolab.data_class: "{{DATA_CLASS}}"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "{{RISK}}"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "{{SKILL_TYPE}}"
  thecolab.pack: "{{PACK}}"
  thecolab.source_url: "{{SOURCE_URL}}"
  thecolab.allowed_domains: "{{ALLOWED_DOMAINS}}"
  thecolab.last_verified: "{{LAST_VERIFIED}}"
  thecolab.health: "untested"
  thecolab.maintainer: "@adam91holt"
---

# {{SKILL_TITLE}}

Keep the workflow concise and operational. Use `scripts/cli.py` for deterministic
inspection or validation, `references/source-notes.md` for detailed provenance,
and the bundled contract and smoke tests for verification.

Return data with the provenance envelope from `scripts/provenance.py`: source
URL, publisher, retrieval time, known data licence and source-stated latest data.
See `references/source-notes.md` for errors and optional spatial output.

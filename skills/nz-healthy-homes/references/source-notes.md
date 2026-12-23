# Source notes

- Primary owner: Tenancy Services (Ministry of Business, Innovation and Employment)
- Primary source: https://www.tenancy.govt.nz/healthy-homes/
- Data licence: Crown copyright. Personal or non-commercial reproduction subject to conditions.
- Declared outbound hosts: www.tenancy.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The CLI reads the introduction and content blocks before the feedback form, including expandable heating guidance. It checks the page title, table of contents targets and update footer. The general disclaimer stops before the separate tool-specific terms. Linked resources are returned as links only.

Each page is unpaginated. Counts refer to text blocks, including the introduction. `latest_data` is the published page update as a New Zealand calendar date. There is no stated refresh schedule. Fixtures preserve trimmed page markup with synthetic body text.

The CLI uses `scripts/provenance.py` for JSON. Exit 2 means invalid topic, 4 blocked or rate limited, 5 unavailable and 6 changed or incomplete page. If the disclaimer cannot be retrieved and parsed, the topic text is withheld.

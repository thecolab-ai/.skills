# Source notes

- Primary owner: Gisborne District Council
- Primary source: https://www.gdc.govt.nz/services/roads/bridge-weights-and-speeds
- Data licence: © Gisborne District Council. Attribute source and copyright. No sale or commercial exploitation.
- Declared outbound hosts: www.gdc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public HTML table without pagination or an independent total. Count
every row before filtering. Require seven headers in order and matching
cell references throughout the table. The fixture uses trimmed table
markup and sample records. Preserve printed Cl1 and CI1 variants. A spacing
rule may appear under Speed. Report it separately without a numeric speed.

The dcterms.modified field describes the whole page. No stated effective
date per row, publication cadence or cache. Exit 2 means invalid input or
no matching label, 4 blocked or rate limited, 5 network failure, 6 missing,
incomplete or changed source. Never replace an unavailable table with zeros.

Council robots.txt excludes search and system paths. This lookup reads the published page directly.

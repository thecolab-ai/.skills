# Source notes

- Primary owner: Queensland Government, Environment, Tourism, Science and Innovation
- Primary source: https://www.data.qld.gov.au/dataset/the-queensland-heritage-register
- Data licence: CC BY 4.0
- Declared outbound hosts: www.data.qld.gov.au, data.des.qld.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the public catalogue page's JSON-LD DataDownload entry. Use the
description's data update month, since the catalogue revision timestamp
can change independently. Follow the XML URL on data.des.qld.gov.au and
stream-parse every State Heritage place, rejecting duplicate references,
bad dates or an incomplete XML document. There is no paging or published
row count. No descriptions, media or hidden resource fields are needed.

The portal lists non-regular updates. At verification the export was
labelled August 2025 with 1,797 entries through 2 August 2024. The register
homepage describes QHR 601175 entered on 29 August 2025, absent from that
file. This lookup cannot establish present coverage.

Fixtures trim the public catalogue and four XML records from the State
of Queensland, The Queensland Heritage Register, under
https://creativecommons.org/licenses/by/4.0/ . Errors include invalid
or unmatched filters (2), missing Brisbane zone (3), blocked (4),
transport (5) or changed, incomplete or inconsistent source (6).
